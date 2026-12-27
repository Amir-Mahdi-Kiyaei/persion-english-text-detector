"""Offline provenance inspection and an in-memory append-only evidence ledger."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from typing import Protocol

from .document_reader import DocumentReadResult
from .operations import Cancellation, check_cancelled, run_local_tool
from .paths import executable_directory, resource_path
from .release_info import C2PA_WORKER_EXECUTABLE
from .result_v2 import EvidenceRecord, ProvenanceResult

C2PA_VERSION = "0.39.0"
C2PA_MIME = {"pdf": "application/pdf", "jpg": "image/jpeg", "png": "image/png"}
BUILTIN_METADATA_TOOLS = {"pdf": "pypdf", "docx": "python-docx"}
METADATA_KEYS = {
    "application", "creatorTool", "producer", "creationDate", "createDate",
    "modifyDate", "modDate", "modified", "created", "lastPrinted", "appVersion",
}
METADATA_KEY_NAMES = {name.lower() for name in METADATA_KEYS}
EXIF_TAGS = ("CreatorTool", "Producer", "CreateDate", "ModifyDate", "Application", "AppVersion")
METADATA_LIMITATION = "متادیتای نرم‌افزار یا زمان سند قابل ویرایش است و منشأ نگارش را مشخص نمی‌کند."
ABSENCE_LIMITATION = "نبود شواهد قابل بررسی، انسانی بودن متن را تأیید نمی‌کند."


class WatermarkDetector(Protocol):
    name: str

    def supports(self, document: DocumentReadResult) -> bool: ...
    def inspect(self, document: DocumentReadResult, cancelled: Cancellation | None) -> tuple[str, EvidenceRecord | None]: ...


def _package_version(package: str) -> str:
    try:
        return version(package)
    except PackageNotFoundError:
        return "unavailable"


def _digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _metadata_fields(values: dict, *, pdf_info: bool = False) -> dict[str, str]:
    allowed = METADATA_KEY_NAMES | {"creator"} if pdf_info else METADATA_KEY_NAMES
    return {
        str(key): str(value)[:256].strip()
        for key, value in values.items()
        if str(key).rsplit(":", 1)[-1].lstrip("/").lower() in allowed
        and isinstance(value, (str, int, float)) and str(value).strip()
    }


def _manifest_observation(scan: dict, file_hash: str, location: str, *, page: int | None = None,
                          image: bool = False) -> EvidenceRecord:
    state = scan.get("validation_state")
    trusted = scan.get("manifest") == "embedded" and state == "trusted"
    if trusted:
        interpretation = "مانیفست تعبیه‌شده و زنجیره اعتماد آن از اعتبارسنجی محلی عبور کردند."
    elif state == "valid":
        interpretation = "مانیفست از نظر فنی معتبر گزارش شد. اعتماد به زنجیره امضا تأیید نشده است."
    elif state == "invalid":
        interpretation = "اعتبارسنجی مانیفست ناموفق بود. کدهای اعتبارسنجی را بررسی کنید."
    else:
        interpretation = "اعتبار مانیفست با بررسی محلی به نتیجه قطعی نرسید."
    return EvidenceRecord(
        "c2pa_manifest", "c2pa-python", C2PA_VERSION, location,
        {**scan, "trust_chain": "trusted" if trusted else "unconfirmed", "revocation_lookup": "offline"},
        "trusted" if trusted else str(state or "inconclusive"),
        interpretation,
        "image_asset" if image else "signed_asset_and_specific_assertions",
        file_hash, page=page,
    )


@dataclass(frozen=True)
class LedgerEntry:
    sequence: int
    file_hash: str
    previous_hash: str
    entry_hash: str
    timestamp: str
    analysis_id: str
    status: str


class EvidenceLedger:
    """Hash-linked receipts for the current session. No document content is retained."""

    def __init__(self) -> None:
        self._entries: list[LedgerEntry] = []
        self._lock = Lock()

    @property
    def entries(self) -> tuple[LedgerEntry, ...]:
        with self._lock:
            return tuple(self._entries)

    def append(self, analysis_id: str, file_hash: str, timestamp: str, outcome: ProvenanceResult) -> LedgerEntry:
        with self._lock:
            previous = self._entries[-1].entry_hash if self._entries else ""
            sequence = len(self._entries) + 1
            payload = [sequence, file_hash, previous, timestamp, analysis_id, asdict(outcome)]
            entry_hash = _digest(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8"))
            entry = LedgerEntry(sequence, file_hash, previous, entry_hash, timestamp, analysis_id, outcome.status)
            self._entries.append(entry)
            return entry


class ProvenanceEngine:
    def __init__(
        self,
        *,
        enable_c2pa: bool | None = None,
        exiftool: str | Path | None = None,
        watermarks: Iterable[WatermarkDetector] = (),
        max_bytes: int = 10 * 1024 * 1024,
    ) -> None:
        self.enable_c2pa = os.getenv("ARTICLE_C2PA") == "1" if enable_c2pa is None else enable_c2pa
        executable = exiftool or os.getenv("ARTICLE_EXIFTOOL")
        self.exiftool = Path(executable) if executable else None
        configured_trust = os.getenv("ARTICLE_C2PA_TRUST_ANCHORS")
        self.trust_path = Path(configured_trust) if configured_trust else None
        self.watermarks = tuple(watermarks)
        self.max_bytes = max_bytes

    def inspect(self, document: DocumentReadResult, cancelled: Cancellation | None = None) -> ProvenanceResult:
        check_cancelled(cancelled)
        kind = document.input_type
        tool = BUILTIN_METADATA_TOOLS.get(kind)
        c2pa_ready = self.enable_c2pa and _package_version("c2pa-python") == C2PA_VERSION
        exif_ready = (self.exiftool and self.exiftool.is_absolute() and
                      not str(self.exiftool).startswith("\\\\") and self.exiftool.is_file())
        if exif_ready and os.name == "nt":
            exif_ready = self.exiftool.suffix.lower() == ".exe"
        capabilities = {
            "metadata": "not_detected" if tool else "not_supported",
            "c2pa": "not_checked" if kind in C2PA_MIME else "not_supported",
            "exiftool": "not_checked" if tool else "not_supported",
            "text_watermark": "not_supported",
        }
        outcome = ProvenanceResult(capabilities=capabilities, limitations=[ABSENCE_LIMITATION])
        if tool:
            outcome.limitations.append(METADATA_LIMITATION)
            tool_version = _package_version(tool)
            for location, fields in document.metadata.items():
                allowed = _metadata_fields(fields, pdf_info=location == "PDF Info")
                if allowed:
                    capabilities["metadata"] = "detected"
                    outcome.evidence.append(EvidenceRecord(
                        "document_metadata", tool, tool_version, location, allowed,
                        "observed_unverified", METADATA_LIMITATION, "document_container", document.file_hash,
                    ))
        c2pa_requested = bool(c2pa_ready and kind in C2PA_MIME)
        exif_requested = bool(exif_ready and tool)
        if c2pa_requested or exif_requested:
            self._inspect_snapshot(document, outcome, c2pa_requested, exif_requested, cancelled)
        if c2pa_ready:
            self._inspect_images(document, outcome, cancelled)
        elif getattr(document, "images", ()):
            outcome.capabilities["c2pa_embedded_images"] = "not_checked"

        for detector in self.watermarks:
            check_cancelled(cancelled)
            key = f"watermark:{detector.name}"
            if not detector.supports(document):
                capabilities[key] = "not_supported"
                continue
            try:
                state, record = detector.inspect(document, cancelled)
                if state not in {"supported", "not_checked", "detected", "not_detected", "not_supported", "error"}:
                    raise ValueError("unknown detector state")
                capabilities[key] = state
                if record is not None:
                    outcome.evidence.append(record)
            except (OSError, ValueError, TimeoutError):
                capabilities[key] = "error"

        if any(e.verification_state in {"trusted", "verified"} and e.confidence_scope != "image_asset" for e in outcome.evidence):
            outcome.status = "evidence_found"
        elif outcome.evidence or "error" in capabilities.values() or any(
            capabilities[key] == "not_checked" for key in ("c2pa", "exiftool")
        ):
            outcome.status = "inconclusive"
        elif tool or "not_detected" in capabilities.values():
            outcome.status = "no_evidence_found"
        return outcome

    def _inspect_snapshot(self, document: DocumentReadResult, outcome: ProvenanceResult, c2pa_ready: bool,
                          exif_ready: bool, cancelled: Cancellation | None) -> None:
        with TemporaryDirectory(prefix="article-provenance-") as private_directory:
            directory = Path(private_directory)
            snapshot = directory / f"asset.{document.input_type}"
            try:
                check_cancelled(cancelled)
                if document.source_path is None:
                    raise OSError("source unavailable")
                with document.source_path.open("rb") as original:
                    data = original.read(self.max_bytes + 1)
                if len(data) > self.max_bytes or _digest(data) != document.file_hash:
                    raise ValueError("source changed")
                snapshot.write_bytes(data)
            except (OSError, ValueError):
                for key, requested in (("c2pa", c2pa_ready), ("exiftool", exif_ready)):
                    if requested:
                        outcome.capabilities[key] = "error"
                outcome.limitations.append("نسخه ثابت فایل برای ابزارهای اختیاری قابل تأیید نبود.")
                return
            if c2pa_ready:
                self._inspect_manifest(snapshot, document, outcome, cancelled)
            if exif_ready:
                self._inspect_exif(snapshot, document, outcome, cancelled)

    def _read_manifest(self, asset: Path, mime: str, cancelled: Cancellation | None) -> tuple[str, dict]:
        if getattr(sys, "frozen", False):
            worker = executable_directory() / C2PA_WORKER_EXECUTABLE
            if not worker.is_file():
                raise OSError("packaged C2PA worker is unavailable")
            arguments = [str(worker), str(asset), mime]
        else:
            worker = resource_path("src", "c2pa_worker.py")
            arguments = [sys.executable, str(worker), str(asset), mime]
        if self.trust_path:
            arguments.append(str(self.trust_path))
        raw = run_local_tool(arguments, asset.parent, timeout=15, cancelled=cancelled)
        scan = json.loads(raw)
        state = {
            "absent": "not_detected", "unsupported": "not_supported", "remote_unchecked": "not_checked",
            "embedded": "detected", "external": "detected",
        }.get(scan.get("manifest"), "error")
        return state, scan

    def _inspect_manifest(self, asset: Path, document: DocumentReadResult, outcome: ProvenanceResult,
                          cancelled: Cancellation | None) -> None:
        try:
            state, scan = self._read_manifest(asset, C2PA_MIME[document.input_type], cancelled)
            outcome.capabilities["c2pa"] = state
            if state == "detected":
                outcome.evidence.append(_manifest_observation(scan, document.file_hash, "C2PA manifest"))
            elif state == "not_detected":
                outcome.limitations.append("اعتبارسنج محلی در این فایل مانیفست قابل بررسی پیدا نکرد.")
            elif state in {"error", "not_checked"}:
                outcome.limitations.append("بررسی محلی مانیفست کامل نشد. دریافت مانیفست از راه دور غیرفعال است.")
        except (OSError, ValueError, TimeoutError):
            outcome.capabilities["c2pa"] = "error"
            outcome.limitations.append("اعتبارسنج محلی C2PA نتوانست بررسی فایل را کامل کند.")

    def _inspect_images(self, document: DocumentReadResult, outcome: ProvenanceResult,
                        cancelled: Cancellation | None) -> None:
        for index, image in enumerate(getattr(document, "images", ()), start=1):
            check_cancelled(cancelled)
            key = f"c2pa_image:{index}"
            suffix = {"image/jpeg": "jpg", "image/png": "png"}.get(image.media_type)
            if suffix is None:
                outcome.capabilities[key] = "not_supported"
                continue
            try:
                with TemporaryDirectory(prefix="article-image-") as private_directory:
                    snapshot = Path(private_directory) / f"asset.{suffix}"
                    if _digest(image.data) != image.file_hash:
                        raise ValueError("image changed")
                    snapshot.write_bytes(image.data)
                    state, scan = self._read_manifest(snapshot, image.media_type, cancelled)
                outcome.capabilities[key] = state
                if state == "detected":
                    observation = _manifest_observation(scan, image.file_hash, image.location,
                                                        page=image.page, image=True)
                    outcome.evidence.append(observation)
            except (OSError, ValueError, TimeoutError):
                outcome.capabilities[key] = "error"

    def _inspect_exif(self, asset: Path, document: DocumentReadResult, outcome: ProvenanceResult,
                      cancelled: Cancellation | None) -> None:
        command = [str(self.exiftool), "-config", ""]
        try:
            tool_version = run_local_tool(command + ["-ver"], asset.parent, timeout=4, cancelled=cancelled).decode().strip()
            if not re.fullmatch(r"\d+(?:\.\d+)+", tool_version):
                raise ValueError("invalid ExifTool version")
            raw = run_local_tool(command + ["-j", "-G1", "-charset", "UTF8", *[f"-{tag}" for tag in EXIF_TAGS],
                                           str(asset)], asset.parent, timeout=10, cancelled=cancelled)
            items = json.loads(raw)
            fields = _metadata_fields(items[0]) if isinstance(items, list) and items and isinstance(items[0], dict) else {}
            outcome.capabilities["exiftool"] = "detected" if fields else "not_detected"
            if fields:
                outcome.evidence.append(EvidenceRecord(
                    "document_metadata", "ExifTool", tool_version, "ExifTool selected tags", fields,
                    "observed_unverified", METADATA_LIMITATION, "document_container", document.file_hash,
                ))
        except (OSError, ValueError, TimeoutError):
            outcome.capabilities["exiftool"] = "error"
            outcome.limitations.append("بررسی متادیتا با ExifTool کامل نشد.")
