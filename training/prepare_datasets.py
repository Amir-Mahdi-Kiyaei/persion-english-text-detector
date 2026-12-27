"""تبدیل CSV/JSONL محلی به قالب استاندارد با provenance.

این اسکریپت هیچ داده‌ای را خودکار دانلود نمی‌کند.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

# اجرای مستقیم `python training/prepare_datasets.py` باید از ریشه پروژه هم import کند.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.dataset_loader import REQUIRED_DATASET_COLUMNS, _read_rows, load_dataset
from src.schemas import DatasetRecord


def _first_text(value: Any) -> str:
    if isinstance(value, list):
        return next((str(item).strip() for item in value if str(item).strip()), "")
    return str(value or "").strip()


def _label(value: Any) -> str:
    normalized = "" if value is None else str(value).strip().lower()
    if normalized in {"human", "0", "false", "person", "human_answer"}:
        return "human"
    if normalized in {"ai", "1", "true", "chatgpt", "gpt", "assistant", "ai_answer", "generated"}:
        return "ai"
    raise ValueError(f"برچسب ناشناخته در prepare_datasets: {value!r}")


def _external_records(input_path: Path, language: str, rows: list[dict[str, Any]]) -> list[DatasetRecord]:
    """Adapter محدود برای قالب استاندارد، HC3 و رکوردهای text/label رایج."""

    records: list[DatasetRecord] = []
    default_source = f"local:{input_path.name}"
    for index, row in enumerate(rows, start=1):
        source = str(row.get("source") or row.get("dataset") or default_source).strip()
        topic = str(row.get("topic_id") or row.get("human_id") or row.get("question_id") or row.get("id") or f"{input_path.stem}-topic-{index}")
        shared_document_id = str(row.get("document_id") or row.get("human_id") or f"{topic}-doc")
        domain = str(row.get("domain") or row.get("category") or "unknown")
        human_answers = row.get("human_answers") or row.get("human_answer")
        ai_answers = row.get("chatgpt_answers") or row.get("ai_answers") or row.get("generated_answers")
        if human_answers or ai_answers:
            for answer_index, answer in enumerate(human_answers or []):
                text = _first_text(answer)
                if text:
                    records.append(DatasetRecord(text, "human", language, source, topic, shared_document_id, "human", domain))
            for answer_index, answer in enumerate(ai_answers or []):
                text = _first_text(answer)
                if text:
                    records.append(DatasetRecord(text, "ai", language, source, topic, shared_document_id, "generator-unknown", domain))
            continue
        text = _first_text(row.get("text") or row.get("generated_text") or row.get("answer") or row.get("content"))
        if text and row.get("label") is not None:
            label = _label(row["label"])
            author = str(row.get("author_or_generator") or row.get("model") or ("human" if label == "human" else "generator-unknown"))
            records.append(DatasetRecord(text, label, language, source, topic, shared_document_id, author, domain))
            continue
        human_text = _first_text(row.get("human_text"))
        ai_text = _first_text(row.get("ai_text") or row.get("generated_text"))
        if human_text:
            records.append(DatasetRecord(human_text, "human", language, source, topic, shared_document_id, "human", domain))
        if ai_text:
            records.append(DatasetRecord(ai_text, "ai", language, source, topic, shared_document_id, "generator-unknown", domain))
        if not human_text and not ai_text and not text:
            raise ValueError(f"ساختار رکورد {index} شناخته‌شده نیست؛ provenance و متن/برچسب را بررسی کنید")
    if not records:
        raise ValueError("هیچ رکورد قابل تبدیل پیدا نشد")
    return records


def _load_source(path: Path, language: str) -> list[DatasetRecord]:
    try:
        return load_dataset(path, language=language)
    except ValueError as standard_error:
        # JSON/JSONL قالب‌های HC3 و مشابه را با adapter محدود می‌خوانیم.
        try:
            rows = _read_rows(path)
        except (OSError, ValueError, json.JSONDecodeError) as external_error:
            raise ValueError(f"قالب استاندارد نیست و خواندن قالب خارجی هم ممکن نشد: {external_error}") from standard_error
        try:
            return _external_records(path, language, rows)
        except ValueError as external_error:
            raise ValueError(f"ساختار دیتاست شناخته‌شده نیست: {external_error}") from standard_error


def prepare(
    input_path: str | Path, output_path: str | Path, language: str | None = None, *, output_format: str | None = None,
) -> int:
    if language not in {"fa", "en"}:
        raise ValueError("language برای prepare باید fa یا en باشد")
    records = _load_source(Path(input_path), language)
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    selected_format = (output_format or output.suffix.lstrip(".")).lower()
    if selected_format in {"jsonl", "ndjson"}:
        with output.open("w", encoding="utf-8", newline="") as handle:
            for record in records:
                handle.write(json.dumps(record.to_dict(), ensure_ascii=False) + "\n")
    elif selected_format == "csv":
        with output.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=sorted(REQUIRED_DATASET_COLUMNS))
            writer.writeheader()
            writer.writerows(record.to_dict() for record in records)
    else:
        raise ValueError("قالب خروجی باید CSV یا JSONL باشد.")
    return len(records)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="تبدیل دیتاست محلی به قالب استاندارد Persian AI Writing Inspector")
    parser.add_argument("--fa", help="مسیر CSV/JSONL فارسی")
    parser.add_argument("--en", help="مسیر CSV/JSONL انگلیسی")
    parser.add_argument("--output-dir", default="data/processed", help="پوشه خروجی")
    parser.add_argument("--format", choices=("csv", "jsonl"), default="csv", help="قالب خروجی محلی")
    return parser


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    args = _parser().parse_args()
    if not args.fa and not args.en:
        raise SystemExit("حداقل یکی از --fa یا --en را بدهید.")
    for language, input_path in (("fa", args.fa), ("en", args.en)):
        if input_path:
            output = Path(args.output_dir) / f"{language}.{args.format}"
            try:
                count = prepare(input_path, output, language=language, output_format=args.format)
            except (OSError, ValueError) as exc:
                print(f"آماده‌سازی {language} انجام نشد: {exc}", file=sys.stderr)
                return 2
            print(f"{language}: {count} رکورد در {output} ذخیره شد")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

