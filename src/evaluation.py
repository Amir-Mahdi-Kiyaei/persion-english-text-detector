"""آموزش مدل پایه و معیارهای ارزیابی واقعی."""

from __future__ import annotations

from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from typing import Any

import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.base import BaseEstimator, TransformerMixin

from .english_preprocess import normalize_english
from .persian_preprocess import normalize_persian
from .schemas import DatasetRecord


def normalize_for_language(text: str, language: str) -> str:
    return normalize_persian(text) if language == "fa" else normalize_english(text)


class LanguageTextNormalizer(BaseEstimator, TransformerMixin):
    """پیش‌پردازش را داخل artifact مدل نگه می‌دارد تا train/inference جدا نشوند."""

    def __init__(self, language: str = "en") -> None:
        self.language = language

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        return [normalize_for_language(str(text), self.language) for text in X]


def build_pipeline(calibrated: bool = False, language: str = "en") -> Pipeline:
    base = LogisticRegression(max_iter=1200, class_weight="balanced", random_state=42)
    classifier = base
    if calibrated:
        classifier = CalibratedClassifierCV(estimator=base, method="sigmoid", cv=3)
    return Pipeline(
        [
            ("normalizer", LanguageTextNormalizer(language)),
            ("tfidf", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=1, sublinear_tf=True)),
            ("classifier", classifier),
        ]
    )


def _scores(model: Pipeline, texts: list[str], ai_index: int) -> np.ndarray:
    classifier = model.named_steps["classifier"]
    if isinstance(classifier, CalibratedClassifierCV):
        probabilities = model.predict_proba(texts)
        return np.asarray(probabilities)[:, ai_index]
    decision = model.decision_function(texts)
    return np.asarray(decision) if ai_index == 1 else -np.asarray(decision)


def select_thresholds(scores: np.ndarray, labels: list[str]) -> dict[str, float]:
    y_true = np.asarray([1 if label == "ai" else 0 for label in labels])
    candidates = np.unique(np.quantile(scores, np.linspace(0.1, 0.9, 17)))
    best_threshold = float(np.median(scores))
    best_f1 = -1.0
    for threshold in candidates:
        predicted = (scores >= threshold).astype(int)
        current = f1_score(y_true, predicted, zero_division=0)
        if current > best_f1:
            best_f1, best_threshold = current, float(threshold)
    distances = np.abs(scores - best_threshold)
    margin = float(np.quantile(distances, 0.2)) if len(distances) else 0.0
    return {
        "ai_threshold": best_threshold,
        "human_threshold": best_threshold,
        "uncertainty_margin": max(margin, 1e-9),
        "selection_method": "validation_f1_with_validation_distance_margin",
    }


def calculate_metrics(
    labels: list[str],
    scores: np.ndarray,
    threshold: float,
    calibrated: bool,
) -> dict[str, Any]:
    y_true = np.asarray([1 if label == "ai" else 0 for label in labels])
    y_pred = (scores >= threshold).astype(int)
    matrix = confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist()
    tn, fp = matrix[0]
    result: dict[str, Any] = {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision": {
            "human": float(precision_score(y_true, y_pred, pos_label=0, zero_division=0)),
            "ai": float(precision_score(y_true, y_pred, pos_label=1, zero_division=0)),
        },
        "recall": {
            "human": float(recall_score(y_true, y_pred, pos_label=0, zero_division=0)),
            "ai": float(recall_score(y_true, y_pred, pos_label=1, zero_division=0)),
        },
        "f1": {
            "human": float(f1_score(y_true, y_pred, pos_label=0, zero_division=0)),
            "ai": float(f1_score(y_true, y_pred, pos_label=1, zero_division=0)),
        },
        "confusion_matrix_labels": ["human", "ai"],
        "confusion_matrix": matrix,
        "false_positive_rate_on_human": float(fp / max(1, tn + fp)),
    }
    if calibrated:
        result["roc_auc"] = float(roc_auc_score(y_true, scores))
        result["brier_score"] = float(brier_score_loss(y_true, scores))
    return result


def train_pipeline(
    train_records: list[DatasetRecord],
    validation_records: list[DatasetRecord],
    test_records: list[DatasetRecord],
    language: str,
    calibrated: bool = False,
) -> tuple[Pipeline, dict[str, Any]]:
    validation_texts = [record.text for record in validation_records]
    test_texts = [record.text for record in test_records]
    pipeline = build_pipeline(calibrated=calibrated, language=language)
    pipeline.fit([record.text for record in train_records], [record.label for record in train_records])
    classes = list(pipeline.classes_)
    ai_index = classes.index("ai")
    validation_scores = _scores(pipeline, validation_texts, ai_index)
    thresholds = select_thresholds(validation_scores, [record.label for record in validation_records])
    test_scores = _scores(pipeline, test_texts, ai_index)
    metrics = calculate_metrics(
        [record.label for record in test_records],
        test_scores,
        thresholds["ai_threshold"],
        calibrated,
    )
    metadata: dict[str, Any] = {
        "language": language,
        "model_name": "tfidf-char-logistic-regression",
        "model_version": "0.1.0",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "library_versions": {
            package: _package_version(package)
            for package in ("scikit-learn", "numpy", "pandas", "joblib", "hazm")
        },
        "classes": classes,
        "calibration": {
            "valid": bool(calibrated),
            "method": "sigmoid_cv3" if calibrated else None,
            "note": "کالیبراسیون فقط در صورت درخواست و وجود داده کافی فعال می‌شود.",
        },
        "score_kind": "calibrated_probability" if calibrated else "raw_score",
        "thresholds": thresholds,
        "evaluation_summary": {
            "test": metrics,
            "counts": {"train": len(train_records), "validation": len(validation_records), "test": len(test_records)},
        },
    }
    return pipeline, metadata


def _package_version(package: str) -> str | None:
    try:
        return version(package)
    except PackageNotFoundError:
        return None

