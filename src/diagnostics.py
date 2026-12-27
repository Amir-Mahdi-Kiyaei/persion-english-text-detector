"""Shareable, content-free local system diagnostics."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import struct
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import Any

from .inference import MAX_MODEL_BYTES, legacy_model_paths, model_paths
from .model_registry import ModelRegistryError, trusted_baseline_sha256
from .operations import run_local_tool
from .paths import user_data_path
from .release_info import BUILD_DATE, PRODUCT_NAME, RELEASE_CHANNEL, RELEASE_VERSION


DIAGNOSTIC_PACKAGES = (
    "PyQt5", "pypdf", "python-docx", "scikit-learn", "numpy", "pandas", "joblib", "hazm",
)


def _package_version(name: str) -> str | None:
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def _safe_local_executable(value: str | Path | None) -> Path | None:
    if not value:
        return None
    text = str(value).strip()
    if not text or text.startswith(("\\\\", "//")):
        return None
    path = Path(text)
    if not path.is_absolute() or not path.is_file():
        return None
    if os.name == "nt" and path.suffix.casefold() != ".exe":
        return None
    try:
        if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
            return None
    except OSError:
        return None
    return path


def _tool_status(
    value: str | Path | None, arguments: tuple[str, ...], *, probe: bool,
) -> dict[str, str]:
    executable = _safe_local_executable(value)
    if executable is None:
        return {"status": "not_configured_or_unavailable", "version": "unavailable"}
    if not probe:
        return {"status": "configured", "version": "not_probed"}
    try:
        with TemporaryDirectory(prefix="article-detector-diagnostic-") as temporary:
            output = run_local_tool([str(executable), *arguments], Path(temporary), timeout=3,
                                    max_output=4096)
        first_line = output.decode("utf-8", errors="replace").splitlines()
        match = re.search(r"\b\d+(?:\.\d+){1,3}(?:[-+][A-Za-z0-9.]+)?\b", first_line[0]) if first_line else None
        # Only a numeric version token survives; arbitrary tool output is discarded.
        return {"status": "available", "version": match.group(0) if match else "version_not_reported"}
    except TimeoutError:
        return {"status": "timeout", "version": "unavailable"}
    except (OSError, ValueError):
        return {"status": "error", "version": "unavailable"}


def _model_status(language: str, model_dir: str | Path | None) -> dict[str, str]:
    root = Path(model_dir) if model_dir is not None else Path("models")
    if not root.is_absolute():
        from .paths import resource_path

        root = resource_path(root)
    canonical, metadata = model_paths(language, root)
    if not canonical.is_file() or not metadata.is_file():
        canonical, metadata = legacy_model_paths(language, root)
    if not canonical.is_file() or not metadata.is_file():
        return {"status": "missing", "sha256": ""}
    try:
        if canonical.stat().st_size > MAX_MODEL_BYTES:
            return {"status": "oversized", "sha256": ""}
        digest = hashlib.sha256(canonical.read_bytes()).hexdigest()
        trusted = trusted_baseline_sha256(language)
    except (OSError, ModelRegistryError):
        return {"status": "unavailable", "sha256": ""}
    return {"status": "trusted_hash_match" if digest == trusted else "untrusted_hash", "sha256": digest}


def collect_system_diagnostics(
    *, model_dir: str | Path | None = None, tesseract_path: str | Path | None = None,
    pdftoppm_path: str | Path | None = None, exiftool_path: str | Path | None = None,
    probe_optional_tools: bool = False,
) -> dict[str, Any]:
    """Report versions and local capability states, never content or full paths."""
    frozen = bool(getattr(sys, "frozen", False))
    try:
        c2pa_version = _package_version("c2pa-python")
    except (ImportError, ValueError):
        c2pa_version = None
    c2pa_status = "not_bundled" if frozen else ("available" if c2pa_version else "unavailable")
    if frozen:
        c2pa_version = None
    return {
        "schema_version": "1.0",
        "product": PRODUCT_NAME,
        "release_version": RELEASE_VERSION,
        "release_channel": RELEASE_CHANNEL,
        "build_date": BUILD_DATE,
        "runtime": {
            "os": platform.system(), "os_release": platform.release(),
            "architecture": platform.machine(), "python_version": platform.python_version(),
            "python_bits": struct.calcsize("P") * 8, "packaged_executable": frozen,
        },
        "packages": {name: _package_version(name) for name in DIAGNOSTIC_PACKAGES},
        "models": {language: _model_status(language, model_dir) for language in ("fa", "en")},
        "optional_capabilities": {
            "pdf_text_extraction": {"status": "available", "version": _package_version("pypdf") or "unavailable"},
            "docx_text_extraction": {"status": "available", "version": _package_version("python-docx") or "unavailable"},
            "ocr_tesseract": _tool_status(tesseract_path, ("--version",), probe=probe_optional_tools),
            "pdf_rasterizer": _tool_status(pdftoppm_path, ("-v",), probe=probe_optional_tools),
            "exiftool": _tool_status(exiftool_path or os.environ.get("ARTICLE_EXIFTOOL"), ("-ver",), probe=probe_optional_tools),
            "c2pa": {"status": c2pa_status, "version": c2pa_version or "unavailable"},
        },
        "storage": {
            "history_location_class": "per_user_local_application_data",
            "history_encrypted": False,
            "automatic_retention": False,
            "history_database_exists": user_data_path("analysis_history.sqlite3", create=False).is_file(),
        },
        "privacy": "No article text, source filename, full path, review note, or user name is included.",
    }


def save_system_diagnostics(path: str | Path, diagnostics: dict[str, Any]) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=destination.parent,
                            prefix=".article-detector-diagnostic-", delete=False) as handle:
        staged = Path(handle.name)
        json.dump(diagnostics, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")
    try:
        os.replace(staged, destination)
    finally:
        staged.unlink(missing_ok=True)
