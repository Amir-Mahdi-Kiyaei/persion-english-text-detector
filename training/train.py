"""آموزش مدل مستقل هر زبان و ذخیره artifact/metadata."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
import platform
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib

# اجرای مستقیم `python training/train.py` باید از ریشه پروژه هم import کند.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.academic_evaluation import PIPELINE_VARIANTS, benchmark_public_model, train_research_pipeline
from src.corpus_split import split_academic_records
from src.dataset_governance import read_manifest, sha256_file, validate_manifest
from src.dataset_loader import load_academic_dataset, load_dataset, split_grouped_records
from src.evaluation import train_pipeline
from src.inference import CANONICAL_ARTIFACTS, ModelUnavailable, load_model

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _active_model_dir() -> Path:
    settings = json.loads((PROJECT_ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
    configured = Path(str(settings.get("model_dir", "models")))
    return (configured if configured.is_absolute() else PROJECT_ROOT / configured).resolve()


def _assert_candidate_directory(path: str | Path) -> Path:
    destination = Path(path).resolve()
    if destination == _active_model_dir():
        raise ValueError("آموزش مستقیم روی پوشه مدل فعال ممنوع است؛ خروجی باید در پوشه کاندیدا جداگانه نوشته شود.")
    return destination


def _sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


@contextmanager
def _publication_lock(directory: Path):
    """Serialize model publishers in the output directory."""
    with (directory / ".training.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)


def _write_model(output_dir: Path, language: str, pipeline, metadata: dict) -> None:
    output_dir = _assert_candidate_directory(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    canonical = CANONICAL_ARTIFACTS[language]
    alias = f"{language}_pipeline.joblib"
    legacy_metadata = f"{language}_metadata.json"
    shared_metadata = "model_metadata.json"
    registry_name = "model_registry.json"
    with TemporaryDirectory(prefix=".training-", dir=output_dir) as temporary:
        staging = Path(temporary)
        joblib.dump({"pipeline": pipeline, "language": language}, staging / canonical)
        metadata["artifact_sha256"] = _sha256(staging / canonical)
        shutil.copyfile(staging / canonical, staging / alias)
        (staging / legacy_metadata).write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        with _publication_lock(output_dir):
            metadata_path = output_dir / shared_metadata
            existing = json.loads(metadata_path.read_text(encoding="utf-8")) if metadata_path.exists() else {}
            if not isinstance(existing, dict) or not isinstance(existing.get("languages", {}), dict):
                raise ValueError("ساختار فایل مشخصات مدل معتبر نیست.")
            languages = {**existing.get("languages", {}), language: metadata}
            combined = {**existing, "schema_version": "1.0", "languages": languages}
            (staging / shared_metadata).write_text(json.dumps(combined, ensure_ascii=False, indent=2), encoding="utf-8")
            registry_path = output_dir / registry_name
            registry_existing = json.loads(registry_path.read_text(encoding="utf-8")) if registry_path.exists() else {}
            registry_models = registry_existing.get("models", {}) if isinstance(registry_existing, dict) else {}
            card = metadata.get("data_card", {}) if isinstance(metadata.get("data_card"), dict) else {}
            model_card = metadata.get("model_card", {}) if isinstance(metadata.get("model_card"), dict) else {}
            registry_record = {
                "model_version": metadata.get("model_version"),
                "language": language,
                "language_scope": [language],
                "training_dataset_version": (
                    f"{card.get('dataset_id')}:{card.get('dataset_version')}" if card.get("dataset_id")
                    else f"sha256:{metadata.get('dataset_sha256', 'not_recorded')}"
                ),
                "evaluation_run": metadata.get("evaluation_run_id", "public_grouped_evaluation"),
                "license": "source-data and artifact redistribution terms require owner review",
                "sha256": metadata["artifact_sha256"],
                "activation_status": "candidate",
                "limitations": model_card.get("limitations", [
                    "Candidate only; independent evaluation and stakeholder review are required before university use."
                ]),
            }
            registry_combined = {
                "schema_version": "1.0",
                "registry_policy": "Descriptive candidate manifest only; it does not authorize loading or activation.",
                "models": {**registry_models, language: registry_record},
            }
            (staging / registry_name).write_text(json.dumps(registry_combined, ensure_ascii=False, indent=2), encoding="utf-8")
            for name in (canonical, alias, legacy_metadata, shared_metadata, registry_name):
                (staging / name).replace(output_dir / name)


def train_language_model(
    language: str,
    data_path: str | Path,
    model_dir: str | Path = "models/candidates",
    calibrated: bool = False,
    allow_demo: bool = False,
    *,
    academic_corpus: bool = False,
    confirm_authorized: bool = False,
    maximum_human_fpr: float | None = None,
    variant: str = "char_logreg",
    seed: int = 42,
    public_model_dir: str | Path | None = None,
    public_model_sha256: str | None = None,
    dataset_manifest: str | Path | None = None,
) -> dict:
    data_path = Path(data_path)
    model_dir = _assert_candidate_directory(model_dir)
    if academic_corpus:
        if not confirm_authorized:
            raise ValueError("پژوهش دانشگاهی به تأیید مجوز استفاده از داده نیاز دارد.")
        if maximum_human_fpr is None or not 0 <= maximum_human_fpr < 1:
            raise ValueError("حداکثر FPR انسانی را طبق سیاست پذیرش پژوهش تعیین کنید.")
        if dataset_manifest is None:
            raise ValueError("آموزش روی داده دانشگاهی به manifest مجوز و منشأ نیاز دارد.")
        manifest_path = Path(dataset_manifest)
        manifest = read_manifest(manifest_path)
        dataset_sha256 = _sha256(data_path)
        academic_records = load_academic_dataset(data_path, language)
        if _sha256(data_path) != dataset_sha256:
            raise ValueError("فایل دیتاست هنگام خواندن تغییر کرده است.")
        validate_manifest(manifest, data_path, language, record_count=len(academic_records))
        manifest_sha256 = sha256_file(manifest_path)
        split = split_academic_records(academic_records, seed=seed)
        pipeline, metadata = train_research_pipeline(
            split, language, variant=variant, calibrated=calibrated, seed=seed, maximum_human_fpr=maximum_human_fpr,
        )
        metadata["trained_at"] = datetime.now(timezone.utc).isoformat()
        metadata["data_card"] = {
            "format": "academic-corpus-v1",
            "sha256": dataset_sha256,
            "manifest_sha256": manifest_sha256,
            "dataset_id": manifest["dataset_id"],
            "dataset_version": manifest["dataset_version"],
            "source_provenance_record_count": len(manifest["source_provenance"]),
            "records": len(academic_records),
            "language": language,
            "variants": sorted({record.document_variant for record in academic_records}),
            "total_distinct_sources": len({record.source for record in academic_records}),
            "authorization": "operator_attested",
        }
        metadata["model_card"] = {
            "scope": "academic_research",
            "status": "pending_independent_validation",
            "limitations": [
                "Author identity is outside the classifier's scope.",
                "Calibration and error estimates concern the supplied evaluation cohort and input unit.",
                "An independent study is required before operational use.",
            ],
        }
        metadata["activation_status"] = "candidate"
        if public_model_dir is not None:
            public_bundle = load_model(language, public_model_dir, trusted_sha256=public_model_sha256)
            if public_bundle.metadata.get("validation_scope") not in {"general_domain_experimental", "public_text_benchmark"}:
                raise ValueError("مقایسه تغییر دامنه به مدل مرجع عمومی نیاز دارد.")
            if public_bundle.metadata.get("dataset_sha256") == dataset_sha256:
                raise ValueError("داده مدل مرجع و مجموعه دانشگاهی باید مستقل باشند.")
            metadata["public_model_comparison"] = {
                **benchmark_public_model(public_bundle, split.records["test"], split.group_ids["test"], seed),
                "evaluation_scope": "public_to_academic_research_shift",
            }
        run_identity = {
            "dataset_sha256": dataset_sha256,
            "language": language,
            "variant": variant,
            "calibrated": calibrated,
            "seed": seed,
            "maximum_human_fpr": maximum_human_fpr,
        }
        metadata["evaluation_run_id"] = hashlib.sha256(
            json.dumps(run_identity, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        metadata["run_environment"] = {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "processor": platform.processor() or "unknown",
            "cpu_count": os.cpu_count(),
            "gpu": "not_requested_cpu_only",
        }
        _write_model(Path(model_dir), language, pipeline, metadata)
        from training.evaluation_reports import write_research_reports

        write_research_reports(metadata, Path(model_dir) / "evaluation")
        return metadata

    if variant != "char_logreg" or seed != 42 or maximum_human_fpr is not None or public_model_dir or public_model_sha256:
        raise ValueError("گزینه‌های پژوهش دانشگاهی به --academic-corpus نیاز دارند.")
    dataset_sha256 = _sha256(data_path)
    records = load_dataset(data_path, language=language)
    if _sha256(data_path) != dataset_sha256:
        raise ValueError("فایل دیتاست هنگام خواندن تغییر کرده است.")
    if not allow_demo and (data_path.name == "sample_demo.csv" or any("demo" in record.source.lower() for record in records)):
        raise ValueError("sample_demo.csv فقط برای تست جریان است و برای آموزش/ارزیابی علمی مجاز نیست.")
    splits = split_grouped_records(records)
    if calibrated and len(splits["train"]) < 12:
        raise ValueError("کالیبراسیون معتبر به داده بیشتری نیاز دارد؛ حداقل ۱۲ رکورد در train لازم است.")
    pipeline, metadata = train_pipeline(
        splits["train"], splits["validation"], splits["test"], language, calibrated=calibrated
    )
    metadata["dataset_path"] = data_path.name
    metadata["dataset_sha256"] = dataset_sha256
    metadata["split_method"] = "grouped_by_topic_id_and_document_id"
    metadata["validation_scope"] = "public_text_benchmark"
    metadata["training_config"] = {"variant": "char_logreg", "seed": 42, "calibrate": calibrated}
    metadata["activation_status"] = "candidate"
    _write_model(Path(model_dir), language, pipeline, metadata)
    return metadata


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="آموزش مدل مستقل فارسی یا انگلیسی")
    parser.add_argument("--language", choices=["fa", "en"], required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--model-dir", default="models/candidates")
    parser.add_argument("--calibrate", action="store_true", help="کالیبراسیون sigmoid در صورت وجود داده کافی")
    parser.add_argument("--allow-demo", action="store_true", help="فقط برای تست فنی؛ برای گزارش علمی استفاده نشود")
    parser.add_argument("--academic-corpus", action="store_true", help="طرح آموزشی پژوهشی با پارتیشن مستقل")
    parser.add_argument("--confirm-authorized", action="store_true", help="تأیید داشتن مجوز و مبنای پردازش داده")
    parser.add_argument("--maximum-human-fpr", type=float, help="سقف FPR انسانی در validation برای پژوهش")
    parser.add_argument("--variant", choices=PIPELINE_VARIANTS, default="char_logreg")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--public-model-dir", help="پوشه مدل مرجع عمومی برای آزمون تغییر دامنه")
    parser.add_argument("--public-model-sha256", help="checksum مورد اعتماد برای مدل عمومی سفارشی")
    parser.add_argument("--dataset-manifest", help="manifest محلی JSON برای corpus دانشگاهی مجاز")
    return parser


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    args = _parser().parse_args()
    try:
        metadata = train_language_model(
            args.language, args.data, args.model_dir, args.calibrate, args.allow_demo,
            academic_corpus=args.academic_corpus, confirm_authorized=args.confirm_authorized,
            maximum_human_fpr=args.maximum_human_fpr, variant=args.variant, seed=args.seed,
            public_model_dir=args.public_model_dir, public_model_sha256=args.public_model_sha256,
            dataset_manifest=args.dataset_manifest,
        )
    except (OSError, ValueError, ModelUnavailable) as exc:
        print(f"آموزش انجام نشد: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(metadata, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

