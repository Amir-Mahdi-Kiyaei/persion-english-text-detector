"""بارگذاری دیتاست استاندارد و split گروهی بدون نشت موضوع/سند."""

from __future__ import annotations

import csv
from datetime import date
import json
from pathlib import Path
import re
from typing import Iterable

from .schemas import AcademicDatasetRecord, DatasetRecord
from .utils import count_words


REQUIRED_DATASET_COLUMNS = {
    "text",
    "label",
    "language",
    "source",
    "topic_id",
    "document_id",
    "author_or_generator",
    "domain",
}

ACADEMIC_COLUMNS = {
    "author_id_pseudonymous",
    "discipline",
    "education_level",
    "license",
    "collection_date",
    "generator_family",
    "generator_version",
    "prompt_family",
    "edit_level",
    "human_verified",
    "source_hash",
    "consent_basis",
    "document_variant",
    "origin_label",
    "label_evidence",
    "assistance_type",
}
LABEL_EVIDENCE = {
    "author_confirmation", "controlled_generation", "creation_trace",
    "editorial_history", "unresolved",
}
QUALITY_FLAGS = {
    "ocr_damaged", "extraction_low_confidence", "references_only", "too_short",
    "non_article", "duplicate", "mixed_language", "formula_heavy", "table_heavy",
}
ACADEMIC_VARIANTS = {
    "human", "ai", "edited", "translated", "paraphrased", "ocr_noisy", "abstract",
    "research_methods", "generated_citations", "formula_heavy", "full_article",
}
_UNSPECIFIED = {"unknown", "none", "n/a", "not_applicable"}


def _clean(value: object) -> str:
    return str(value if value is not None else "").strip()


def _record_from_mapping(row: dict[str, object], row_number: int) -> DatasetRecord:
    values = {key: _clean(row.get(key, "")) for key in REQUIRED_DATASET_COLUMNS}
    if not values["text"]:
        raise ValueError(f"ردیف {row_number}: text خالی است")
    if values["label"] not in {"human", "ai"}:
        raise ValueError(f"ردیف {row_number}: label باید human یا ai باشد")
    if values["language"] not in {"fa", "en"}:
        raise ValueError(f"ردیف {row_number}: language باید fa یا en باشد")
    for field in ("source", "topic_id", "document_id"):
        if not values[field]:
            raise ValueError(f"ردیف {row_number}: {field} برای provenance الزامی است")
    return DatasetRecord(**values)


def _read_rows(path: Path) -> list[dict[str, object]]:
    if path.suffix.lower() in {".jsonl", ".ndjson"}:
        rows = []
        with path.open("r", encoding="utf-8") as handle:
            for number, line in enumerate(handle, start=1):
                if line.strip():
                    value = json.loads(line)
                    if not isinstance(value, dict):
                        raise ValueError(f"خط {number}: هر رکورد JSONL باید object باشد")
                    rows.append(value)
        return rows
    if path.suffix.lower() == ".json":
        value = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(value, dict):
            value = value.get("records", value.get("data", []))
        if not isinstance(value, list):
            raise ValueError("JSON باید آرایه‌ای از رکوردها یا کلید records/data داشته باشد")
        return [item for item in value if isinstance(item, dict)]
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def load_dataset(path: str | Path, language: str | None = None) -> list[DatasetRecord]:
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"دیتاست پیدا نشد: {file_path}")
    rows = _read_rows(file_path)
    if not rows:
        raise ValueError("دیتاست خالی است")
    missing = REQUIRED_DATASET_COLUMNS - set(rows[0])
    if missing:
        raise ValueError("ستون‌های provenance ناقص‌اند: " + ", ".join(sorted(missing)))
    records = [_record_from_mapping(row, index) for index, row in enumerate(rows, start=2)]
    if language:
        records = [record for record in records if record.language == language]
    if not records:
        raise ValueError(f"برای زبان {language} رکوردی وجود ندارد")
    if {record.label for record in records} != {"human", "ai"}:
        raise ValueError("برای آموزش باید هر دو برچسب human و ai وجود داشته باشد")
    return records


def load_academic_dataset(
    path: str | Path, language: str,
) -> list[AcademicDatasetRecord]:
    """Read documented provenance for research. The operator verifies consent."""
    rows = _read_rows(Path(path))
    if not rows:
        raise ValueError("دیتاست پژوهشی خالی است.")
    required = (REQUIRED_DATASET_COLUMNS - {"author_or_generator", "domain"}) | ACADEMIC_COLUMNS
    records = []
    for index, row in enumerate(rows, start=2):
        if required - row.keys():
            raise ValueError(f"ردیف {index}: ستون‌های قرارداد پژوهشی ناقص‌اند.")
        base = _record_from_mapping({**row, "domain": "academic_article"}, index)
        if count_words(base.text) < 35:
            raise ValueError(f"ردیف {index}: متن برای corpus پژوهشی کمتر از ۳۵ واژه است و باید از gold کنار گذاشته شود.")
        values = {key: _clean(row[key]) for key in ACADEMIC_COLUMNS}
        if not all(values.values()) or values["license"].casefold() in _UNSPECIFIED:
            raise ValueError(f"ردیف {index}: مجوز و مقادیر منشأ پژوهشی باید ثبت شوند.")
        if values["consent_basis"].casefold() in _UNSPECIFIED:
            raise ValueError(f"ردیف {index}: مبنای استفاده از داده لازم است.")
        if any(getattr(base, key).casefold() in _UNSPECIFIED for key in ("source", "topic_id", "document_id")):
            raise ValueError(f"ردیف {index}: شناسه منبع، موضوع و سند لازم است.")
        try:
            date.fromisoformat(values["collection_date"])
        except ValueError as exc:
            raise ValueError(f"ردیف {index}: collection_date باید تاریخ ISO باشد.") from exc
        source_hash = values["source_hash"].lower()
        if re.fullmatch(r"[a-f0-9]{64}", source_hash) is None:
            raise ValueError(f"ردیف {index}: source_hash باید SHA-256 باشد.")
        verified = values["human_verified"].lower()
        if verified not in {"true", "false"} or values["document_variant"] not in ACADEMIC_VARIANTS:
            raise ValueError(f"ردیف {index}: human_verified یا document_variant نامعتبر است.")
        if values["origin_label"] != base.label or values["label_evidence"] not in LABEL_EVIDENCE:
            raise ValueError(f"ردیف {index}: origin_label باید با label برابر و label_evidence معتبر باشد.")
        if values["label_evidence"] == "unresolved":
            raise ValueError(f"ردیف {index}: برچسب حل‌نشده برای ارزیابی gold قابل قبول نیست.")
        if base.label == "human" and (verified != "true" or values["author_id_pseudonymous"].casefold() in _UNSPECIFIED):
            raise ValueError(f"ردیف {index}: رکورد انسانی باید تأییدشده و دارای شناسه مستعار باشد.")
        if base.label == "human" and values["label_evidence"] not in {"author_confirmation", "editorial_history"}:
            raise ValueError(f"ردیف {index}: برچسب انسانی به تأیید نویسنده یا سابقه نگارش معتبر نیاز دارد.")
        if base.label == "ai" and any(
            values[key].casefold() in _UNSPECIFIED
            for key in ("generator_family", "generator_version", "prompt_family")
        ):
            raise ValueError(f"ردیف {index}: منشأ مولد و خانواده پرامپت لازم است.")
        if base.label == "ai" and values["label_evidence"] not in {"controlled_generation", "creation_trace"}:
            raise ValueError(f"ردیف {index}: برچسب AI به ردّ ایجاد یا تولید کنترل‌شده نیاز دارد.")
        raw_flags = row.get("quality_flags", [])
        if isinstance(raw_flags, str):
            try:
                raw_flags = json.loads(raw_flags) if raw_flags.strip() else []
            except json.JSONDecodeError as exc:
                raise ValueError(f"ردیف {index}: quality_flags باید آرایه JSON باشد.") from exc
        if not isinstance(raw_flags, list) or any(not isinstance(flag, str) for flag in raw_flags):
            raise ValueError(f"ردیف {index}: quality_flags باید آرایه رشته‌ها باشد.")
        flags = tuple(sorted({flag.strip() for flag in raw_flags}))
        if set(flags) - QUALITY_FLAGS:
            raise ValueError(f"ردیف {index}: quality_flags مقدار ناشناخته دارد.")
        if set(flags) & {"references_only", "too_short", "non_article", "duplicate", "mixed_language"}:
            raise ValueError(f"ردیف {index}: quality_flags این رکورد را از gold دودویی خارج می‌کند.")
        if base.language == language:
            records.append(AcademicDatasetRecord(
                **base.to_dict(), **{**values, "human_verified": verified == "true", "source_hash": source_hash},
                quality_flags=flags,
            ))
    if {record.label for record in records} != {"human", "ai"}:
        raise ValueError("دیتاست پژوهشی زبان انتخاب‌شده باید هر دو کلاس را داشته باشد.")
    return records


def split_grouped_records(
    records: Iterable[DatasetRecord],
    test_size: float = 0.2,
    validation_size: float = 0.2,
    random_state: int = 42,
) -> dict[str, list[DatasetRecord]]:
    """تقسیم بر اساس topic_id و document_id؛ رکورد هم‌گروه split نمی‌شود."""

    import random

    records = list(records)
    if not 0 < test_size < 1 or not 0 < validation_size < 1 or test_size + validation_size >= 1:
        raise ValueError("test_size و validation_size باید مثبت و مجموعشان کمتر از یک باشد")
    groups: dict[str, list[DatasetRecord]] = {}
    for record in records:
        group = f"{record.topic_id}::{record.document_id}"
        groups.setdefault(group, []).append(record)
    if len(groups) < 3:
        raise ValueError("برای ارزیابی مستقل حداقل سه گروه topic/document لازم است")
    keys = list(groups)
    random.Random(random_state).shuffle(keys)
    test_count = max(1, round(len(keys) * test_size))
    validation_count = max(1, round(len(keys) * validation_size))
    if test_count + validation_count >= len(keys):
        test_count, validation_count = 1, 1
    test_keys = set(keys[:test_count])
    validation_keys = set(keys[test_count : test_count + validation_count])
    train = [record for key, values in groups.items() if key not in test_keys | validation_keys for record in values]
    validation = [record for key, values in groups.items() if key in validation_keys for record in values]
    test = [record for key, values in groups.items() if key in test_keys for record in values]
    for name, subset in (("train", train), ("validation", validation), ("test", test)):
        if {record.label for record in subset} != {"human", "ai"}:
            raise ValueError(f"split {name} هر دو کلاس را ندارد؛ گروه‌ها یا دیتاست را افزایش دهید")
    return {"train": train, "validation": validation, "test": test}

