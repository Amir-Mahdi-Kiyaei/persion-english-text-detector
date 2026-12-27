"""Optional local OCR. Recognized text is kept separate from source text."""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from time import monotonic
from typing import Protocol

from ._document_process import run_document_process
from .operations import check_cancelled


class OcrUnavailable(RuntimeError):
    """The configured OCR tool or required language data is unavailable."""


@dataclass(frozen=True)
class OcrPage:
    text: str = ""
    mean_word_confidence: float | None = None
    failed: bool = False


class OcrProvider(Protocol):
    def recognize(
        self,
        data: bytes,
        pages: Sequence[int],
        *,
        cancelled: Callable[[], bool] | None = None,
    ) -> dict[int, OcrPage]: ...


def _parse_tsv(data: bytes) -> OcrPage:
    lines: dict[tuple[str, ...], list[str]] = {}
    confidence: list[float] = []
    for line in data.decode("utf-8", errors="replace").splitlines():
        fields = line.split("\t", 11)
        if len(fields) < 12 or fields[0] != "5" or not fields[11].strip():
            continue
        lines.setdefault(tuple(fields[1:5]), []).append(fields[11].strip())
        try:
            value = float(fields[10])
        except ValueError:
            continue
        if 0 <= value <= 100:
            confidence.append(value)
    return OcrPage(
        "\n".join(" ".join(words) for words in lines.values()),
        sum(confidence) / len(confidence) if confidence else None,
    )


class TesseractOcr:
    """Use separately installed and explicitly selected Tesseract and pdftoppm."""

    def __init__(self, tesseract_path: str | Path, pdftoppm_path: str | Path) -> None:
        self.tesseract_path = Path(tesseract_path)
        self.pdftoppm_path = Path(pdftoppm_path)

    def available(self, cancelled: Callable[[], bool] | None = None) -> bool:
        paths = self.tesseract_path, self.pdftoppm_path
        try:
            if not all(path.is_absolute() and not str(path).startswith("\\\\") and path.is_file() for path in paths):
                return False
            langs = run_document_process(
                [str(self.tesseract_path), "--list-langs"], b"", 5, cancelled, max_output=64 * 1024
            )
            run_document_process([str(self.pdftoppm_path), "-v"], b"", 5, cancelled, max_output=64 * 1024)
        except (OSError, subprocess.SubprocessError):
            return False
        return {b"fas", b"eng"}.issubset(langs.split())

    def recognize(
        self,
        data: bytes,
        pages: Sequence[int],
        *,
        cancelled: Callable[[], bool] | None = None,
    ) -> dict[int, OcrPage]:
        if not self.available(cancelled):
            raise OcrUnavailable("برای OCR مسیر دو برنامه محلی و داده‌های زبانی fas و eng را بررسی کنید.")
        results: dict[int, OcrPage] = {}
        deadline = monotonic() + 60
        for page in pages[:12]:
            check_cancelled(cancelled)
            remaining = deadline - monotonic()
            if remaining <= 0:
                break
            try:
                # A dash selects stdin for PDF input. Omitting a raster prefix
                # writes the single raster page to stdout without a disk copy.
                raster = run_document_process(
                    [str(self.pdftoppm_path), "-f", str(page), "-l", str(page),
                     "-singlefile", "-scale-to", "2400", "-png", "-"],
                    data, min(remaining, 15), cancelled, max_output=24 * 1024 * 1024,
                )
                remaining = deadline - monotonic()
                if remaining <= 0:
                    break
                tsv = run_document_process(
                    [str(self.tesseract_path), "stdin", "stdout", "-l", "fas+eng", "tsv"],
                    raster, min(remaining, 20), cancelled, max_output=4 * 1024 * 1024,
                )
                results[page] = _parse_tsv(tsv)
            except (OSError, subprocess.SubprocessError):
                results[page] = OcrPage(failed=True)
        return results
