"""تقسیم متن به پاراگراف و قطعه‌های قابل تحلیل."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .language_detector import detect_language
from .utils import WORD_RE, count_words


@dataclass
class Segment:
    segment_id: int
    text: str
    language: str
    word_count: int
    analyzable: bool


def split_paragraphs(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"\n\s*\n+", text or "") if part.strip()]


def split_sentences(text: str) -> list[str]:
    pieces = re.split(r"(?<=[.!?؟!])\s+|\n+", text or "")
    return [piece.strip() for piece in pieces if piece.strip()]


def _chunks_for_paragraph(paragraph: str, max_words: int) -> list[str]:
    if count_words(paragraph) <= max_words and detect_language(paragraph) != "mixed":
        return [paragraph]
    chunks: list[str] = []
    start = offset = size = 0
    language = None
    for sentence in split_sentences(paragraph):
        pos = paragraph.index(sentence, offset)
        offset = pos + len(sentence)
        words = list(WORD_RE.finditer(sentence))
        lang = detect_language(sentence)
        if size and (size + len(words) > max_words or
                     (lang in {"fa", "en"} and language in {"fa", "en"} and language != lang)):
            chunks.append(paragraph[start:pos].strip())
            start, size, language = pos, 0, None
        if lang in {"fa", "en"}:
            language = lang
        size += len(words)
        for i in range(max_words, len(words), max_words):
            end = pos + words[i].start()
            chunks.append(paragraph[start:end].strip())
            start, size = end, size - max_words
    if paragraph[start:].strip():
        chunks.append(paragraph[start:].strip())
    return chunks or [paragraph]


def segment_text(text: str, max_words: int = 240, min_words: int = 35) -> list[Segment]:
    paragraphs = split_paragraphs(text)
    if not paragraphs and text.strip():
        paragraphs = [text.strip()]
    segments: list[Segment] = []
    offset = 0
    for paragraph in paragraphs:
        for piece in _chunks_for_paragraph(paragraph, max_words):
            pos = text.index(piece, offset)
            gap = text[offset:pos]
            offset = pos + len(piece)
            words = count_words(piece)
            language = detect_language(piece)
            if segments and language in {"fa", "en"}:
                previous = segments[-1]
                if (previous.language == language and previous.word_count + words <= max_words
                        and (not previous.analyzable or words < min_words)):
                    previous.text += gap + piece
                    previous.word_count += words
                    previous.analyzable = previous.word_count >= min_words
                    continue
                # Share a full window with its short neighbour, keeping exact source spans.
                total = previous.word_count + words
                if (previous.language == language and total >= 2 * min_words
                        and (not previous.analyzable or words < min_words)):
                    combined = previous.text + gap + piece
                    boundary = list(WORD_RE.finditer(combined))[total // 2].start()
                    previous.text = combined[:boundary].rstrip()
                    previous.word_count = total // 2
                    previous.analyzable = True
                    piece = combined[boundary:]
                    words = total - previous.word_count
            segments.append(
                Segment(
                    segment_id=len(segments) + 1,
                    text=piece,
                    language=language,
                    word_count=words,
                    analyzable=words >= min_words,
                )
            )
    return segments

