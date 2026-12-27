"""Offline model research with group-held-out calibration and evaluation."""

from __future__ import annotations

from time import perf_counter
from typing import Any

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, confusion_matrix, roc_auc_score
from sklearn.pipeline import FeatureUnion, Pipeline

from .corpus_split import CorpusSplit
from .evaluation import _package_version, _scores, build_pipeline
from .features import descriptive_features
from .schemas import AcademicDatasetRecord, DatasetRecord
from .utils import count_words


PIPELINE_VARIANTS = ("char_logreg", "word_char_logreg", "lexical_gradient_boosting")
_LABELS = ("human", "ai", "inconclusive")


class LexicalFeatures(BaseEstimator, TransformerMixin):
    def fit(self, texts, labels=None):
        return self

    def transform(self, texts):
        return [[value for key, value in descriptive_features(text).items() if key != "language"] for text in texts]


class ResearchPipeline(Pipeline):
    """Text pipeline with optional sigmoid calibration on independent groups."""

    def __init__(self, steps, calibrator=None):
        super().__init__(steps)
        self.calibrator = calibrator

    def decision_function(self, texts):
        if hasattr(self.steps[-1][1], "decision_function"):
            return super().decision_function(texts)
        return super().predict_proba(texts)[:, 1]

    def predict_proba(self, texts):
        if self.calibrator is None:
            return super().predict_proba(texts)
        # Pipeline.decision_function targets classes_[1]. Calibrator classes_
        # share the same labels and order as the fitted pipeline.
        decision = np.asarray(self.decision_function(texts)).reshape(-1, 1)
        return self.calibrator.predict_proba(decision)


def _research_pipeline(variant: str, language: str, seed: int) -> Pipeline:
    pipeline = build_pipeline(language=language)
    if variant == "word_char_logreg":
        pipeline.steps[1] = ("tfidf", FeatureUnion([
            ("char", pipeline.named_steps["tfidf"]),
            ("word", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
        ]))
    if variant == "lexical_gradient_boosting":
        pipeline.steps[1:] = [
            ("features", LexicalFeatures()),
            ("classifier", HistGradientBoostingClassifier(class_weight="balanced", random_state=seed)),
        ]
    elif variant in {"char_logreg", "word_char_logreg"}:
        pipeline.named_steps["classifier"].set_params(random_state=seed)
    else:
        raise ValueError("روش پژوهشی ناشناخته است.")
    return ResearchPipeline(pipeline.steps)


def threshold_predictions(scores: np.ndarray, human_cutoff: float, ai_cutoff: float) -> np.ndarray:
    return np.where(scores < human_cutoff, "human", np.where(scores > ai_cutoff, "ai", "inconclusive"))


def select_research_thresholds(scores: np.ndarray, labels: list[str], maximum_human_fpr: float) -> dict:
    if not 0 <= maximum_human_fpr < 1:
        raise ValueError("حداکثر FPR انسانی باید در بازه [۰، ۱) باشد.")
    if set(labels) != {"human", "ai"} or len(scores) != len(labels) or not np.isfinite(scores).all():
        raise ValueError("انتخاب آستانه به امتیاز معتبر و هر دو کلاس نیاز دارد.")
    target = np.asarray(labels)
    candidates = np.unique(np.quantile(scores, np.linspace(0, 1, min(len(scores), 101))))
    midpoints = (candidates[:-1] + candidates[1:]) / 2
    candidates = np.sort(np.concatenate((candidates, midpoints)))
    below_counts = [
        tuple(int(np.sum((scores < cutoff) & (target == label))) for label in _LABELS[:2])
        for cutoff in candidates
    ]
    above_counts = [
        tuple(int(np.sum((scores > cutoff) & (target == label))) for label in _LABELS[:2])
        for cutoff in candidates
    ]
    human_total = labels.count("human")
    ai_total = labels.count("ai")
    best_key = (-1.0, 0, -1, -1)
    best_cutoffs = None
    for ai_index, (fp, tp) in enumerate(above_counts):
        if fp / human_total > maximum_human_fpr:
            continue
        ai_f1 = 2 * tp / (ai_total + tp + fp)
        for human_index, (tn, fn) in enumerate(below_counts[:ai_index + 1]):
            human_f1 = 2 * tn / (human_total + tn + fn)
            key = ((human_f1 + ai_f1) / 2, tn + fn + fp + tp, -fp, tn)
            if key > best_key:
                best_key = key
                best_cutoffs = (human_index, ai_index)
    human_index, ai_index = best_cutoffs
    low, high = float(candidates[human_index]), float(candidates[ai_index])
    return {
        "human_cutoff": low,
        "ai_cutoff": high,
        "ai_threshold": (low + high) / 2,
        "human_threshold": (low + high) / 2,
        "uncertainty_margin": (high - low) / 2,
        "validation_human_fpr_limit": maximum_human_fpr,
        "selection_method": "validation_macro_f1_subject_to_human_fpr",
    }


def _ratio(numerator: int | float, denominator: int | float) -> float | None:
    return float(numerator / denominator) if denominator else None


def _classification_metrics(matrix: np.ndarray, *, independent_groups: int | None = None) -> dict:
    totals = matrix.sum(axis=1)
    predicted = matrix.sum(axis=0)
    count = int(totals.sum())
    f1 = [_ratio(2 * matrix[index, index], totals[index] + predicted[index]) for index in range(2)]
    recalls = [_ratio(matrix[index, index], totals[index]) for index in range(2)]
    return {
        "n": count,
        "human_n": int(totals[0]),
        "ai_n": int(totals[1]),
        "label_prevalence": {
            "human": _ratio(totals[0], count),
            "ai": _ratio(totals[1], count),
        },
        "accuracy": _ratio(matrix[0, 0] + matrix[1, 1], count),
        "macro_f1": float(np.mean(f1)) if None not in f1 else None,
        "balanced_accuracy": float(np.mean(recalls)) if None not in recalls else None,
        "precision": {name: _ratio(matrix[index, index], predicted[index]) for index, name in enumerate(_LABELS[:2])},
        "recall": {name: _ratio(matrix[index, index], totals[index]) for index, name in enumerate(_LABELS[:2])},
        "f1": dict(zip(_LABELS[:2], f1)),
        "confusion_matrix_rows": list(_LABELS[:2]),
        "confusion_matrix_columns": list(_LABELS),
        "confusion_matrix": matrix.tolist(),
        "false_positive_rate_on_human": _ratio(matrix[0, 1], totals[0]),
        "abstention_rate": _ratio(predicted[2], count),
        "abstention_rate_by_label": {name: _ratio(matrix[index, 2], totals[index]) for index, name in enumerate(_LABELS[:2])},
        "small_subgroup": count < 30 or (independent_groups is not None and independent_groups < 10),
    }


def _calibration_metrics(labels: np.ndarray, scores: np.ndarray) -> dict:
    true_ai = labels == "ai"
    reliability = []
    ece = 0.0
    groups = np.minimum((scores * 10).astype(int), 9)
    for index in range(10):
        selected = groups == index
        count = int(selected.sum())
        confidence = float(scores[selected].mean()) if count else None
        observed = float(true_ai[selected].mean()) if count else None
        reliability.append({
            "lower": index / 10, "upper": (index + 1) / 10,
            "n": count, "mean_probability": confidence, "observed_ai_frequency": observed,
        })
        if count:
            ece += count / len(scores) * abs(confidence - observed)
    return {
        "brier_score": float(brier_score_loss(true_ai, scores)),
        "ece": float(ece),
        "roc_auc": float(roc_auc_score(true_ai, scores)) if len(set(labels)) == 2 else None,
        "pr_auc_average_precision": float(average_precision_score(true_ai, scores)) if len(set(labels)) == 2 else None,
        "reliability_bins": reliability,
    }


def _grouped_intervals(
    labels: np.ndarray, predicted: np.ndarray, group_ids: list[int], seed: int,
) -> dict:
    ids = np.asarray(group_ids)
    group_matrices = []
    for group in sorted(set(group_ids)):
        subset = ids == group
        group_matrices.append(confusion_matrix(labels[subset], predicted[subset], labels=_LABELS)[:2])
    if len(group_matrices) < 2:
        return {"state": "insufficient_groups", "groups": len(group_matrices)}

    metrics = ("macro_f1", "balanced_accuracy", "false_positive_rate_on_human", "abstention_rate")
    samples = {name: [] for name in metrics}
    rng = np.random.default_rng(seed)
    matrices = np.asarray(group_matrices)
    for _ in range(400):
        combined = matrices[rng.integers(0, len(matrices), size=len(matrices))].sum(axis=0)
        summary = _classification_metrics(combined)
        for name in metrics:
            if summary[name] is not None:
                samples[name].append(summary[name])
    degenerate = [name for name, values in samples.items() if len(set(values)) < 2]
    intervals = {
        name: [float(limit) for limit in np.quantile(values, [0.025, 0.975])] if name not in degenerate else None
        for name, values in samples.items()
    }
    return {
        "state": "estimated",
        "method": "group_percentile_bootstrap",
        "confidence_level": 0.95,
        "groups": len(matrices),
        "resamples": 400,
        "effective_resamples": {name: len(values) for name, values in samples.items()},
        "metrics_without_resample_variation": degenerate,
        "intervals": intervals,
    }


def _summarize(
    records: list[AcademicDatasetRecord] | list[DatasetRecord], scores: np.ndarray, thresholds: dict, calibrated: bool,
) -> tuple[dict, np.ndarray, np.ndarray]:
    labels = np.asarray([record.label for record in records])
    predicted = threshold_predictions(scores, thresholds["human_cutoff"], thresholds["ai_cutoff"])
    metrics = _classification_metrics(confusion_matrix(labels, predicted, labels=_LABELS)[:2])
    true_ai = labels == "ai"
    metrics["ranking"] = {
        "roc_auc": float(roc_auc_score(true_ai, scores)) if len(set(labels)) == 2 else None,
        "pr_auc_average_precision": float(average_precision_score(true_ai, scores)) if len(set(labels)) == 2 else None,
    }
    if calibrated:
        metrics["calibration"] = _calibration_metrics(labels, scores)
    return metrics, labels, predicted


def _majority_baseline(
    train: list[AcademicDatasetRecord], records: list[AcademicDatasetRecord], group_ids: list[int], seed: int,
) -> dict:
    train_labels = [record.label for record in train]
    majority = max(("human", "ai"), key=train_labels.count)
    labels = np.asarray([record.label for record in records])
    predicted = np.full(len(records), majority)
    metrics = _classification_metrics(confusion_matrix(labels, predicted, labels=_LABELS)[:2])
    metrics["confidence_intervals"] = _grouped_intervals(labels, predicted, group_ids, seed)
    return {"training_majority_class": majority, **metrics}


def _length_band(record: AcademicDatasetRecord) -> str:
    words = count_words(record.text)
    if words < 90:
        return "under_90_words"
    if words <= 240:
        return "90_to_240_words"
    return "over_240_words"


def train_research_pipeline(
    split: CorpusSplit, language: str, *, variant: str, calibrated: bool, seed: int, maximum_human_fpr: float,
) -> tuple[Pipeline, dict[str, Any]]:
    records = split.records
    train = records["train"]
    pipeline = _research_pipeline(variant, language, seed)
    training_start = perf_counter()
    pipeline.fit([record.text for record in train], [record.label for record in train])
    if calibrated:
        calibration = records["calibration"]
        calibration_text = [record.text for record in calibration]
        signal = pipeline.decision_function(calibration_text)
        sigmoid = LogisticRegression(random_state=seed)
        sigmoid.fit(np.asarray(signal).reshape(-1, 1), [record.label for record in calibration])
        pipeline.calibrator = sigmoid
    training_seconds = perf_counter() - training_start
    ai_index = list(pipeline.classes_).index("ai")

    def score(data: list[AcademicDatasetRecord]) -> np.ndarray:
        texts = [record.text for record in data]
        if calibrated:
            return np.asarray(pipeline.predict_proba(texts))[:, ai_index]
        decision = np.asarray(pipeline.decision_function(texts))
        return decision if ai_index == 1 else -decision

    validation = records["validation"]
    validation_scores = score(validation)
    thresholds = select_research_thresholds(validation_scores, [record.label for record in validation], maximum_human_fpr)
    validation_metrics, _, _ = _summarize(validation, validation_scores, thresholds, calibrated)

    test = records["test"]
    scoring_start = perf_counter()
    test_scores = score(test)
    scoring_seconds = perf_counter() - scoring_start
    test_metrics, labels, predicted = _summarize(test, test_scores, thresholds, calibrated)
    test_metrics["confidence_intervals"] = _grouped_intervals(labels, predicted, split.group_ids["test"], seed)
    test_metrics["subgroups"] = {}
    cohorts = {
        "discipline": [record.discipline for record in test],
        "language": [record.language for record in test],
        "length": [_length_band(record) for record in test],
        "document_variant": [record.document_variant for record in test],
        "quality_flags": [",".join(record.quality_flags) or "none" for record in test],
    }
    for dimension, values in cohorts.items():
        cohorts_array = np.asarray(values)
        test_metrics["subgroups"][dimension] = {}
        for name in sorted(set(values)):
            mask = cohorts_array == name
            test_metrics["subgroups"][dimension][name] = _classification_metrics(
                confusion_matrix(labels[mask], predicted[mask], labels=_LABELS)[:2],
                independent_groups=len(set(np.asarray(split.group_ids["test"])[mask].tolist())),
            )
    majority_baseline = {
        "validation": _majority_baseline(train, validation, split.group_ids["validation"], seed),
        "test": _majority_baseline(train, test, split.group_ids["test"], seed),
    }

    return pipeline, {
        "language": language,
        "model_name": variant,
        "model_version": "0.2.0-research",
        "validation_scope": "academic_research",
        "classes": list(pipeline.classes_),
        "library_versions": {
            package: _package_version(package) for package in ("scikit-learn", "numpy", "pandas", "joblib", "hazm")
        },
        "training_config": {"variant": variant, "seed": seed, "calibrate": calibrated},
        "thresholds": thresholds,
        "calibration": {"valid": calibrated, "method": "disjoint_group_sigmoid" if calibrated else None},
        "score_kind": "calibrated_probability" if calibrated else "raw_score",
        "evaluation_summary": {
            "validation": validation_metrics,
            "test": test_metrics,
            "majority_class_baseline": majority_baseline,
            "counts": {name: len(rows) for name, rows in records.items()},
            "training_seconds": training_seconds,
            "test_scoring_seconds": scoring_seconds,
            "test_records_per_second": len(test) / max(scoring_seconds, 1e-9),
        },
        "split_method": "disjoint_connected_provenance_groups",
        "leakage_audit": split.audit,
    }


def benchmark_public_model(
    bundle,
    test: list[AcademicDatasetRecord] | list[DatasetRecord],
    group_ids: list[int],
    seed: int,
) -> dict:
    """Score held-out records with the frozen public model policy."""
    model = bundle.pipeline
    ai_index = list(model.classes_).index("ai")
    calibrated = (
        bundle.metadata.get("score_kind") == "calibrated_probability"
        and bundle.metadata.get("calibration", {}).get("valid") is True
    )
    started = perf_counter()
    texts = [record.text for record in test]
    scores = np.asarray(model.predict_proba(texts))[:, ai_index] if calibrated else _scores(model, texts, ai_index)
    elapsed = perf_counter() - started
    settings = bundle.metadata["thresholds"]
    midpoint, margin = settings["ai_threshold"], settings["uncertainty_margin"]
    thresholds = {"human_cutoff": midpoint - margin, "ai_cutoff": midpoint + margin}
    metrics, labels, predictions = _summarize(test, scores, thresholds, calibrated)
    metrics["confidence_intervals"] = _grouped_intervals(labels, predictions, group_ids, seed)
    return {
        "artifact_sha256": bundle.metadata.get("artifact_sha256"),
        "thresholds": thresholds,
        "test": metrics,
        "test_scoring_seconds": elapsed,
        "test_records_per_second": len(test) / max(elapsed, 1e-9),
    }
