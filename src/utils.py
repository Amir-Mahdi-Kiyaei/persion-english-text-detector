"""توابع کوچک و بدون وابستگی به UI."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .paths import resource_path


WORD_RE = re.compile(r"[^\W_]+(?:‌[^\W_]+)*", re.UNICODE)
_SHA256_RE = re.compile(r"^[a-fA-F0-9]{64}$")

DEFAULT_SETTINGS: dict[str, Any] = {
    "max_file_size_mb": 10,
    "minimum_words": 35,
    "minimum_segment_words": 35,
    "segment_max_words": 240,
    "model_dir": "models",
    "trusted_model_hashes": {},
    "academic_model_metadata_hashes": {},
}


def _bounded_int(value: object, default: int, minimum: int, maximum: int) -> int:
    return value if type(value) is int and minimum <= value <= maximum else default


def _hash_map(value: object) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {
        language: digest.lower()
        for language, digest in value.items()
        if language in {"fa", "en"} and isinstance(digest, str) and _SHA256_RE.fullmatch(digest)
    }


def count_words(text: str) -> int:
    return len(WORD_RE.findall(text or ""))


def load_settings(path: str | Path | None = None) -> dict[str, Any]:
    settings_path = Path(path) if path else resource_path("config", "settings.json")
    defaults = dict(DEFAULT_SETTINGS)
    try:
        if settings_path.stat().st_size > 64 * 1024:
            return defaults
        with settings_path.open("r", encoding="utf-8") as handle:
            loaded = json.load(handle)
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError):
        return defaults
    if not isinstance(loaded, dict):
        return defaults

    defaults["max_file_size_mb"] = _bounded_int(loaded.get("max_file_size_mb"), 10, 1, 100)
    defaults["minimum_words"] = _bounded_int(loaded.get("minimum_words"), DEFAULT_SETTINGS["minimum_words"], 1, 10_000)
    defaults["minimum_segment_words"] = _bounded_int(loaded.get("minimum_segment_words"), 35, 1, 2_000)
    defaults["segment_max_words"] = _bounded_int(loaded.get("segment_max_words"), 240, 1, 10_000)
    if defaults["segment_max_words"] < defaults["minimum_segment_words"]:
        defaults["segment_max_words"] = max(240, defaults["minimum_segment_words"])
    model_dir = loaded.get("model_dir")
    if isinstance(model_dir, str) and 0 < len(model_dir) <= 1024 and "\x00" not in model_dir:
        defaults["model_dir"] = model_dir
    defaults["trusted_model_hashes"] = _hash_map(loaded.get("trusted_model_hashes"))
    defaults["academic_model_metadata_hashes"] = _hash_map(loaded.get("academic_model_metadata_hashes"))
    return defaults


def normalize_input_type(value: str | None) -> str:
    if not value:
        return "text"
    value = str(value).lower().lstrip(".")
    return value if value in {"text", "txt", "docx", "pdf"} else "text"

