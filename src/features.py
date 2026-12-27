"""ویژگی‌های توصیفی سبک‌شناختی؛ این‌ها مدرک منشأ متن نیستند."""

from __future__ import annotations

import re
from collections import Counter
from statistics import mean, pstdev
from typing import Any

from .text_segmentation import split_paragraphs, split_sentences
from .utils import count_words


WORD_RE = re.compile(r"[^\W_]+(?:‌[^\W_]+)*", re.UNICODE)
PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)


def descriptive_features(text: str, language: str = "unknown") -> dict[str, Any]:
    words = WORD_RE.findall(text or "")
    sentences = split_sentences(text)
    paragraphs = split_paragraphs(text)
    sentence_lengths = [count_words(sentence) for sentence in sentences] or [0]
    paragraph_lengths = [count_words(paragraph) for paragraph in paragraphs] or [0]
    bigrams = list(zip(words, words[1:]))
    repeated_bigrams = sum(count - 1 for count in Counter(bigrams).values() if count > 1)
    char_count = len(text or "")
    return {
        "language": language,
        "word_count": len(words),
        "character_count": char_count,
        "sentence_count": len(sentences),
        "paragraph_count": len(paragraphs),
        "average_sentence_words": round(mean(sentence_lengths), 2),
        "sentence_length_std": round(pstdev(sentence_lengths), 2) if len(sentence_lengths) > 1 else 0.0,
        "paragraph_length_std": round(pstdev(paragraph_lengths), 2) if len(paragraph_lengths) > 1 else 0.0,
        "lexical_diversity": round(len(set(word.casefold() for word in words)) / len(words), 4) if words else 0.0,
        "repeated_bigram_ratio": round(repeated_bigrams / max(1, len(bigrams)), 4),
        "punctuation_ratio": round(len(PUNCT_RE.findall(text or "")) / max(1, char_count), 4),
        "zwnj_ratio": round((text or "").count("‌") / max(1, char_count), 4),
    }

