"""Local authorization-manifest checks for academic evaluation datasets."""

from __future__ import annotations

from datetime import date
import hashlib
import json
from pathlib import Path
import re
from typing import Any


_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")
_UNKNOWN = {"", "unknown", "none", "n/a", "not_applicable", "unresolved"}
MAX_MANIFEST_BYTES = 256 * 1024


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_manifest(path: str | Path) -> dict[str, Any]:
    source = Path(path)
    with source.open("rb") as handle:
        raw = handle.read(MAX_MANIFEST_BYTES + 1)
    if len(raw) > MAX_MANIFEST_BYTES:
        raise ValueError("اندازه manifest از سقف مجاز بیشتر است.")
    try:
        manifest = json.loads(raw)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("manifest باید JSON معتبر باشد.") from exc
    if not isinstance(manifest, dict):
        raise ValueError("manifest باید یک object JSON باشد.")
    return manifest


def validate_manifest(
    manifest: dict[str, Any], dataset_path: str | Path, language: str, *, record_count: int | None = None,
) -> dict[str, Any]:
    """Validate operator-supplied provenance and bind it to exact local bytes.

    This verifies completeness and file identity, not the truth of an authorization claim.
    """
    dataset = Path(dataset_path)
    if manifest.get("schema_version") != "1.0":
        raise ValueError("schema_version در manifest باید 1.0 باشد.")
    allowed = {
        "schema_version", "dataset_id", "dataset_version", "language", "format", "dataset_sha256",
        "record_count", "owner_group", "license_or_authorization", "consent_scope", "retention_policy",
        "authorization_attested", "created_at", "source_provenance",
    }
    if set(manifest) - allowed:
        raise ValueError("manifest فیلد ناشناخته دارد؛ مسیر یا داده شناسایی‌کننده را به آن اضافه نکنید.")
    if language not in {"fa", "en"} or manifest.get("language") != language:
        raise ValueError("زبان manifest با مطالعه انتخاب‌شده سازگار نیست.")
    for field in ("dataset_id", "dataset_version", "owner_group", "license_or_authorization", "consent_scope", "retention_policy"):
        value = manifest.get(field)
        if not isinstance(value, str) or value.strip().casefold() in _UNKNOWN:
            raise ValueError(f"فیلد {field} در manifest باید مشخص و قابل بازبینی باشد.")
    for field in ("dataset_id", "dataset_version", "owner_group"):
        if _SAFE_ID.fullmatch(str(manifest[field])) is None:
            raise ValueError(f"فیلد {field} باید شناسه ساده باشد، نه مسیر یا اطلاعات شخصی.")
    if manifest.get("authorization_attested") is not True:
        raise ValueError("برای مطالعه باید مجوز/مبنای استفاده توسط اپراتور تأیید شود.")
    try:
        date.fromisoformat(str(manifest.get("created_at", "")))
    except ValueError as exc:
        raise ValueError("created_at باید تاریخ ISO باشد.") from exc
    extension = dataset.suffix.lower()
    formats = {".csv": "csv", ".jsonl": "jsonl", ".ndjson": "jsonl"}
    if extension not in formats or manifest.get("format") != formats[extension]:
        raise ValueError("format manifest باید با قالب CSV یا JSONL فایل محلی برابر باشد.")
    expected = str(manifest.get("dataset_sha256", "")).lower()
    if not _SHA256.fullmatch(expected):
        raise ValueError("dataset_sha256 در manifest معتبر نیست.")
    actual = sha256_file(dataset)
    if actual != expected:
        raise ValueError("SHA-256 فایل دیتاست با manifest مطابقت ندارد.")
    sources = manifest.get("source_provenance")
    if not isinstance(sources, list) or not sources:
        raise ValueError("source_provenance باید دست‌کم یک منبع مستند داشته باشد.")
    for index, source in enumerate(sources, start=1):
        if not isinstance(source, dict):
            raise ValueError(f"منبع {index} در source_provenance معتبر نیست.")
        if set(source) != {"source_type", "provenance", "license_or_authorization", "consent_scope"}:
            raise ValueError(f"منبع {index} در source_provenance فیلد ناشناخته دارد.")
        for field in ("source_type", "provenance", "license_or_authorization", "consent_scope"):
            value = source.get(field)
            if not isinstance(value, str) or value.strip().casefold() in _UNKNOWN:
                raise ValueError(f"فیلد {field} برای منبع {index} باید مستند باشد.")
    declared_count = manifest.get("record_count")
    if type(declared_count) is not int or declared_count < 1:
        raise ValueError("record_count باید عدد صحیح مثبت باشد.")
    if record_count is not None and declared_count != record_count:
        raise ValueError("record_count در manifest با تعداد رکوردهای معتبر برابر نیست.")
    return {"dataset_sha256": actual, "manifest": manifest}
