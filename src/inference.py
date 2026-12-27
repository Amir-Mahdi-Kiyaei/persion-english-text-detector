"""بارگذاری امن مدل‌های محلی و پیش‌بینی مستقل برای هر زبان."""

from __future__ import annotations

import hashlib
import io
import json
import math
from dataclasses import dataclass
from functools import lru_cache
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

import joblib

from .model_registry import ModelRegistryError, trusted_baseline_sha256



class ModelUnavailable(RuntimeError):
    pass


@dataclass
class ModelBundle:
    pipeline: Any
    metadata: dict[str, Any]


@dataclass
class Prediction:
    classification: str
    score: float | None
    score_kind: str
    estimated_ai_probability: float | None


CANONICAL_ARTIFACTS = {"fa": "persian_detector.joblib", "en": "english_detector.joblib"}
BASELINE_DIGESTS = {
    "fa": "fdbe4c2d877b6c760152e2fd536115583c27234c6c54aaa65b7830dd1d7af07f",
    "en": "efcabe3df50aac483117d5574f8fd7cb3969759a885c21b2660d4a1d9875f4ca",
}
MAX_MODEL_BYTES = 128 * 1024 * 1024


def model_paths(language: str, model_dir: str | Path = "models") -> tuple[Path, Path]:
    root = Path(model_dir)
    return root / CANONICAL_ARTIFACTS[language], root / "model_metadata.json"


def legacy_model_paths(language: str, model_dir: str | Path = "models") -> tuple[Path, Path]:
    root = Path(model_dir)
    return root / f"{language}_pipeline.joblib", root / f"{language}_metadata.json"


def load_model(
    language: str,
    model_dir: str | Path = "models",
    *,
    trusted_sha256: str | None = None,
    approved_academic_metadata_sha256: str | None = None,
) -> ModelBundle:
    if language not in {"fa", "en"}:
        raise ModelUnavailable("برای این زبان مدل مستقل وجود ندارد.")
    pipeline_path, metadata_path = model_paths(language, model_dir)
    if not pipeline_path.exists() or not metadata_path.exists():
        pipeline_path, metadata_path = legacy_model_paths(language, model_dir)
    if not pipeline_path.exists() or not metadata_path.exists():
        raise ModelUnavailable(f"مدل {language} آموزش‌دیده و معتبر در دسترس نیست.")
    try:
        with metadata_path.open("rb") as handle:
            metadata_bytes = handle.read(1024 * 1024 + 1)
        if len(metadata_bytes) > 1024 * 1024:
            raise ValueError("metadata size limit exceeded")
        metadata_root = json.loads(metadata_bytes)
        metadata = metadata_root.get("languages", {}).get(language, metadata_root)
        if metadata.get("language") != language or any(
            not isinstance(metadata.get(key, {}), dict)
            for key in ("library_versions", "calibration", "thresholds")
        ):
            raise ValueError("invalid metadata")
        with pipeline_path.open("rb") as handle:
            payload = handle.read(MAX_MODEL_BYTES + 1)
    except Exception as exc:
        raise ModelUnavailable(f"خواندن مدل {language} ممکن نیست؛ فایل محلی را بررسی کنید.") from exc
    digest = hashlib.sha256(payload).hexdigest()
    try:
        expected = str(trusted_sha256 or trusted_baseline_sha256(language)).lower()
    except ModelRegistryError as exc:
        raise ModelUnavailable(str(exc)) from exc
    declared = metadata.get("artifact_sha256", expected)
    if len(payload) > MAX_MODEL_BYTES or digest != expected or str(declared).lower() != expected:
        raise ModelUnavailable("اثر انگشت مدل با فهرست مدل‌های مورد اعتماد هم‌خوانی ندارد.")
    saved_versions = metadata.get("library_versions", {})
    for package in ("scikit-learn", "joblib", "numpy", "hazm"):
        saved = saved_versions.get(package)
        current = _package_version(package)
        if saved and saved != current:
            raise ModelUnavailable(f"نسخه {package} مدل ({saved}) با محیط فعلی ({current}) سازگار نیست؛ مدل را دوباره آموزش دهید.")
    try:
        artifact = _deserialize_verified_model(payload)
    except Exception as exc:
        raise ModelUnavailable(f"خواندن مدل {language} ممکن نیست؛ فایل محلی را بررسی کنید.") from exc
    if not isinstance(artifact, dict) or "pipeline" not in artifact:
        raise ModelUnavailable("ساختار artifact مدل معتبر نیست.")
    if artifact.get("language", language) != language:
        raise ModelUnavailable("زبان مدل با مسیر آن هم‌خوانی ندارد.")
    pipeline = artifact["pipeline"]
    if not hasattr(pipeline, "named_steps") or "normalizer" not in pipeline.named_steps:
        raise ModelUnavailable("پیش‌پردازش متن همراه مدل ذخیره نشده است؛ مدل را با نسخه فعلی دوباره آموزش دهید.")
    metadata = {
        **metadata,
        "artifact_sha256": digest,
        "academic_validation_verified": (
            digest != BASELINE_DIGESTS[language]
            and metadata.get("validation_scope") == "academic_article"
            and metadata.get("activation_status") == "approved_for_scope"
            and isinstance(metadata.get("model_card"), dict)
            and metadata["model_card"].get("status") == "approved_for_scope"
            and approved_academic_metadata_sha256 is not None
            and hashlib.sha256(metadata_bytes).hexdigest() == str(approved_academic_metadata_sha256).lower()
        ),
    }
    if digest == BASELINE_DIGESTS[language]:
        metadata["validation_scope"] = "general_domain_experimental"
    return ModelBundle(pipeline, metadata)


@lru_cache(maxsize=2)
def _deserialize_verified_model(payload: bytes) -> dict:
    # Only payloads that passed load_model's independent trust checks reach this cache.
    return joblib.load(io.BytesIO(payload))


def _package_version(package: str) -> str | None:
    try:
        return version(package)
    except PackageNotFoundError:
        return None


def predict(bundle: ModelBundle, text: str, language: str) -> Prediction:
    pipeline = bundle.pipeline
    metadata = bundle.metadata
    classes = list(getattr(pipeline, "classes_", metadata.get("classes", [])))
    if "ai" not in classes or "human" not in classes:
        raise ModelUnavailable("ترتیب کلاس‌های مدل شامل human و ai نیست.")
    ai_index = classes.index("ai")
    calibrated = metadata.get("score_kind") == "calibrated_probability" and metadata.get("calibration", {}).get("valid") is True
    try:
        if calibrated:
            score = float(pipeline.predict_proba([text])[0][ai_index])
        else:
            decision = pipeline.decision_function([text])
            score = float(decision[0] if ai_index == 1 else -decision[0])
        thresholds = metadata.get("thresholds", {})
        threshold = float(thresholds.get("ai_threshold", 0.5 if calibrated else 0.0))
        margin = float(thresholds.get("uncertainty_margin", 0.0))
        human_cutoff = float(thresholds.get("human_cutoff", threshold - margin))
        ai_cutoff = float(thresholds.get("ai_cutoff", threshold + margin))
        if not all(map(math.isfinite, (score, human_cutoff, ai_cutoff))) or human_cutoff > ai_cutoff:
            raise ValueError("invalid cutoffs")
    except (AttributeError, IndexError, RuntimeError, TypeError, ValueError) as exc:
        raise ModelUnavailable("امتیاز یا آستانه مدل نامعتبر است.") from exc
    if human_cutoff <= score <= ai_cutoff:
        classification = "inconclusive"
    else:
        classification = "ai_like" if score > ai_cutoff else "human_like"
    return Prediction(
        classification=classification,
        score=score,
        score_kind="calibrated_probability" if calibrated else "raw_score",
        estimated_ai_probability=score if calibrated else None,
    )

