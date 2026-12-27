"""تشخیص ساده و قابل توضیح زبان فارسی/انگلیسی."""

from __future__ import annotations

import re
from collections import Counter


PERSIAN_LETTER_RE = re.compile(r"[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff]")
LATIN_LETTER_RE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]")


def language_counts(text: str) -> Counter[str]:
    return Counter(
        {
            "fa": sum(c.isalpha() for c in PERSIAN_LETTER_RE.findall(text or "")),
            "en": len(LATIN_LETTER_RE.findall(text or "")),
        }
    )


def detect_language(text: str, min_letters: int = 3) -> str:
    counts = language_counts(text)
    fa_count, en_count = counts["fa"], counts["en"]
    total = fa_count + en_count
    if total < min_letters:
        return "unknown"
    if fa_count and en_count:
        fa_ratio = fa_count / total
        if 0.20 <= fa_ratio <= 0.80:
            return "mixed"
        return "fa" if fa_ratio > 0.80 else "en"
    return "fa" if fa_count else "en"


def detect_language_by_override(text: str, override: str = "auto") -> str:
    if override in {"fa", "en"}:
        return override
    return detect_language(text)

