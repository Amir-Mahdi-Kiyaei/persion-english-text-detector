"""پیش‌پردازش سبک برای مسیر مستقل انگلیسی."""

from __future__ import annotations

import re
import unicodedata


def normalize_english(text: str) -> str:
    if not text:
        return ""
    normalized = unicodedata.normalize("NFKC", text).replace("\ufeff", "")
    normalized = re.sub(r"[ \t\r\f\v]+", " ", normalized)
    normalized = re.sub(r" *\n *", "\n", normalized)
    return normalized.strip()

