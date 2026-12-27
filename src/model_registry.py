"""Read-only allowlist for the frozen, locally shipped baseline models."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from .paths import resource_path


REGISTRY_PATH = resource_path("config", "model_registry.json")
_SHA256 = re.compile(r"^[a-f0-9]{64}$")


class ModelRegistryError(ValueError):
    """The trusted model registry is missing or malformed."""


@lru_cache(maxsize=1)
def load_registry() -> dict[str, Any]:
    try:
        raw = REGISTRY_PATH.read_bytes()
        if len(raw) > 1024 * 1024:
            raise ValueError("registry size limit")
        registry = json.loads(raw)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        raise ModelRegistryError("فهرست محلی مدل‌های مورد اعتماد قابل خواندن نیست.") from exc
    if not isinstance(registry, dict) or registry.get("schema_version") != "1.0":
        raise ModelRegistryError("نسخه فهرست مدل معتبر نیست.")
    models = registry.get("models")
    if not isinstance(models, dict) or set(models) != {"fa", "en"}:
        raise ModelRegistryError("فهرست باید baseline فارسی و انگلیسی را مشخص کند.")
    for language, record in models.items():
        if not isinstance(record, dict) or record.get("language") != language:
            raise ModelRegistryError("مدخل زبان در فهرست مدل معتبر نیست.")
        if not isinstance(record.get("sha256"), str) or not _SHA256.fullmatch(record["sha256"]):
            raise ModelRegistryError("اثر انگشت مدل در فهرست معتبر نیست.")
        if record.get("activation_status") != "frozen_baseline":
            raise ModelRegistryError("فهرست فقط baseline ثابت را می‌تواند مجاز کند.")
    return registry


def trusted_baseline_sha256(language: str) -> str:
    if language not in {"fa", "en"}:
        raise ModelRegistryError("زبان مدل در فهرست وجود ندارد.")
    return str(load_registry()["models"][language]["sha256"])
