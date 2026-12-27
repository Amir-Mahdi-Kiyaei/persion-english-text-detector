"""Validate a local academic corpus and its authorization manifest without training."""

from __future__ import annotations

import argparse
import csv
import copy
import hashlib
import io
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.corpus_split import split_academic_records
from src.dataset_governance import read_manifest, validate_manifest
from src.dataset_loader import load_academic_dataset


def export_dataset(records, source_manifest: dict, path: str | Path, manifest_path: str | Path | None = None) -> tuple[Path, Path]:
    """Export validated rows locally as CSV or JSONL and bind a new manifest."""
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    rows = [record.to_dict() for record in records]
    if output.suffix.lower() == ".csv":
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows({
            **row,
            "quality_flags": json.dumps(row.get("quality_flags", []), ensure_ascii=False),
        } for row in rows)
        output.write_text(stream.getvalue(), encoding="utf-8-sig")
        data_format = "csv"
    elif output.suffix.lower() in {".jsonl", ".ndjson"}:
        output.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
        data_format = "jsonl"
    else:
        raise ValueError("پسوند خروجی باید CSV یا JSONL باشد.")
    manifest = copy.deepcopy(source_manifest)
    manifest["format"] = data_format
    manifest["dataset_sha256"] = hashlib.sha256(output.read_bytes()).hexdigest()
    manifest["record_count"] = len(rows)
    manifest["dataset_version"] = str(manifest["dataset_version"]) + "-normalized"
    sidecar = Path(manifest_path) if manifest_path else output.with_suffix(".manifest.json")
    sidecar.parent.mkdir(parents=True, exist_ok=True)
    sidecar.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return output, sidecar


def validate_dataset(data_path: str | Path, manifest_path: str | Path, language: str) -> dict:
    records = load_academic_dataset(data_path, language)
    manifest = read_manifest(manifest_path)
    bound = validate_manifest(manifest, data_path, language, record_count=len(records))
    split = split_academic_records(records)
    return {
        "status": "admissible_for_research_review",
        "validation_scope": "dataset_schema_and_operator_attestation_only",
        "dataset_id": manifest["dataset_id"],
        "dataset_version": manifest["dataset_version"],
        "language": language,
        "dataset_sha256": bound["dataset_sha256"],
        "records": len(records),
        "label_counts": {label: sum(record.label == label for record in records) for label in ("human", "ai")},
        "split_counts": {name: len(rows) for name, rows in split.records.items()},
        "leakage_audit": split.audit,
        "limitations": [
            "Manifest validation checks declared fields and file hash; it does not independently establish legal authorization or label truth.",
            "Passing schema and split checks does not validate a model or authorize operational use.",
        ],
    }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="اعتبارسنجی آفلاین دیتاست دانشگاهی و manifest منشأ")
    parser.add_argument("--data", required=True, help="CSV یا JSONL محلی با ستون‌های academic-corpus-v1")
    parser.add_argument("--manifest", required=True, help="manifest محلی JSON؛ بدون دانلود داده")
    parser.add_argument("--language", required=True, choices=("fa", "en"))
    parser.add_argument("--report", help="مسیر اختیاری گزارش JSON بدون متن مقاله یا مسیر محلی")
    parser.add_argument("--export", help="خروجی اختیاری رکوردهای معتبر به CSV یا JSONL محلی")
    parser.add_argument("--export-manifest", help="مسیر اختیاری manifest جدید برای خروجی تبدیل‌شده")
    args = parser.parse_args()
    try:
        result = validate_dataset(args.data, args.manifest, args.language)
        if args.export:
            rows = load_academic_dataset(args.data, args.language)
            source_manifest = read_manifest(args.manifest)
            exported, new_manifest = export_dataset(rows, source_manifest, args.export, args.export_manifest)
            result["normalized_export"] = {"format": exported.suffix.lstrip("."), "records": len(rows)}
            result["new_manifest"] = new_manifest.name
        rendered = json.dumps(result, ensure_ascii=False, indent=2)
        if args.report:
            output = Path(args.report)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(rendered + "\n", encoding="utf-8")
        print(rendered)
    except (OSError, ValueError, KeyError) as exc:
        print(f"اعتبارسنجی دیتاست انجام نشد: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
