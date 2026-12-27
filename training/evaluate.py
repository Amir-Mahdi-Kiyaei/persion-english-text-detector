"""نمایش نتایج یا بازآزمایی خط مبنا روی آزمون گروهی ثبت‌شده."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def replay_public_test(language: str, model_dir: str, source: str, expected_sha256: str | None, model_sha256: str | None) -> dict:
    from src.academic_evaluation import benchmark_public_model
    from src.dataset_loader import load_dataset, split_grouped_records
    from src.inference import load_model

    bundle = load_model(language, model_dir, trusted_sha256=model_sha256)
    if bundle.metadata.get("validation_scope") not in {"general_domain_experimental", "public_text_benchmark"}:
        raise ValueError("این فرمان فقط آزمون گروهی ثبت‌شده مدل مرجع عمومی را بازسازی می‌کند.")
    if bundle.metadata.get("split_method") != "grouped_by_topic_id_and_document_id":
        raise ValueError("شیوه تقسیم ارزیابی مدل مرجع پشتیبانی نمی‌شود.")
    stored_sha256 = bundle.metadata.get("dataset_sha256")
    if stored_sha256 and expected_sha256 and stored_sha256.lower() != expected_sha256.lower():
        raise ValueError("SHA-256 اعلام‌شده با مشخصات مدل مطابقت ندارد.")
    expected_sha256 = expected_sha256 or stored_sha256
    if not expected_sha256:
        raise ValueError("برای مدل قدیمی SHA-256 فایل داده را با --dataset-sha256 وارد کنید.")
    with Path(source).open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    if digest.lower() != expected_sha256.lower():
        raise ValueError("SHA-256 داده ارزیابی مطابقت ندارد.")

    seed = bundle.metadata.get("training_config", {}).get("seed", 42)
    full_corpus = load_dataset(source, language=language)
    with Path(source).open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != digest:
            raise ValueError("فایل داده ارزیابی هنگام خواندن تغییر کرده است.")
    records = split_grouped_records(full_corpus, random_state=seed)["test"]
    group_numbers = {}
    groups = [group_numbers.setdefault((row.topic_id, row.document_id), len(group_numbers)) for row in records]
    return {
        **benchmark_public_model(bundle, records, groups, seed),
        "evaluation_scope": "public_held_out_record_review",
        "dataset_sha256": digest,
        "seed": seed,
    }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="نمایش ارزیابی واقعی مدل ذخیره‌شده")
    parser.add_argument("--language", choices=["fa", "en"], required=True)
    parser.add_argument("--model-dir", default="models")
    parser.add_argument("--full", action="store_true", help="نمایش کارت مدل، ممیزی و معیارهای ارزیابی")
    parser.add_argument("--replay-public-test", metavar="CSV", help="بازآزمایی گروه test مرجع با آستانه ثابت")
    parser.add_argument("--dataset-sha256", help="checksum قابل اعتماد داده مرجع بدون manifest")
    parser.add_argument("--model-sha256", help="checksum قابل اعتماد مدل سفارشی")
    args = parser.parse_args()
    if args.replay_public_test:
        from src.inference import ModelUnavailable

        try:
            result = replay_public_test(
                args.language, args.model_dir, args.replay_public_test, args.dataset_sha256, args.model_sha256,
            )
        except (OSError, ValueError, ModelUnavailable) as exc:
            print(f"بازآزمایی انجام نشد. {exc}", file=sys.stderr)
            return 2
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    path = Path(args.model_dir) / "model_metadata.json"
    legacy_path = Path(args.model_dir) / f"{args.language}_metadata.json"
    if not path.exists():
        path = legacy_path
    if not path.exists():
        print("ارزیابی معتبر انجام نشده؛ metadata مدل موجود نیست.")
        return 0
    metadata_root = json.loads(path.read_text(encoding="utf-8"))
    metadata = metadata_root.get("languages", {}).get(args.language, metadata_root)
    summary = metadata.get("evaluation_summary")
    if not summary or "test" not in summary:
        print("ارزیابی معتبر انجام نشده.")
        return 0
    result = metadata if args.full else summary
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

