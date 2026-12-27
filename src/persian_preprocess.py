"""نرمال‌سازی محافظه‌کارانه‌ی فارسی بدون حذف نشانه‌های سبکی."""

from __future__ import annotations

import re
import unicodedata

try:  # Hazm برای نرمال‌سازی تخصصی فارسی اختیاری است؛ fallback صریح حفظ می‌شود.
    from hazm import Normalizer as HazmNormalizer
except ImportError:  # pragma: no cover - به محیط نصب وابسته است.
    HazmNormalizer = None


ARABIC_TO_PERSIAN = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ۀ": "ه", "ة": "ت"})
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "۰۱۲۳۴۵۶۷۸۹")
HORIZONTAL_SPACE_RE = re.compile(r"[ \t\r\f\v\u00a0\u2000-\u200a]+")
_HAZM_NORMALIZER = HazmNormalizer() if HazmNormalizer is not None else None


def normalize_persian(text: str) -> str:
    """نسخه‌ای مناسب مدل بساز، اما نیم‌فاصله و نشانه‌گذاری را حفظ کن."""

    if not text:
        return ""
    normalized = unicodedata.normalize("NFC", text)
    if _HAZM_NORMALIZER is not None:
        # Hazm ممکن است نیم‌فاصله را دست‌کاری کند؛ آن را موقتاً محفوظ می‌کنیم.
        marker = "\ue000"
        normalized = _HAZM_NORMALIZER.normalize(normalized.replace("‌", marker)).replace(marker, "‌")
    normalized = normalized.translate(ARABIC_TO_PERSIAN)
    normalized = normalized.translate(ARABIC_DIGITS)
    normalized = normalized.replace("\ufeff", "").replace("\u00a0", " ")
    normalized = HORIZONTAL_SPACE_RE.sub(" ", normalized)
    normalized = re.sub(r" *\n *", "\n", normalized)
    return normalized.strip()


def persian_words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+(?:‌[^\W_]+)*", normalize_persian(text), re.UNICODE)

