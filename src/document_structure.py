"""Conservative structure hints for academic articles in Persian and English."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .language_detector import detect_language


@dataclass(frozen=True)
class DocumentSection:
    kind: str
    title: str
    location: str
    page: int | None
    start: int
    end: int
    text: str
    language: str


@dataclass(frozen=True)
class SourceBlock:
    text: str
    location: str
    page: int | None = None
    hint: str = ""


HEADING_LABELS = {
    "abstract": "abstract",
    "چکیده": "abstract",
    "keywords": "keywords",
    "key words": "keywords",
    "کلیدواژه‌ها": "keywords",
    "کلیدواژه ها": "keywords",
    "واژگان کلیدی": "keywords",
    "introduction": "introduction",
    "مقدمه": "introduction",
    "background": "background",
    "literature review": "background",
    "theoretical framework": "background",
    "پیشینه پژوهش": "background",
    "مبانی نظری": "background",
    "چارچوب نظری": "background",
    "method": "method",
    "methods": "method",
    "methodology": "method",
    "materials and methods": "method",
    "research methods": "method",
    "روش پژوهش": "method",
    "روش تحقیق": "method",
    "روش‌شناسی": "method",
    "روش شناسی": "method",
    "مواد و روش‌ها": "method",
    "results": "results",
    "findings": "results",
    "یافته‌ها": "results",
    "یافته ها": "results",
    "نتایج": "results",
    "discussion": "discussion",
    "بحث": "discussion",
    "conclusions": "conclusion",
    "conclusion": "conclusion",
    "نتیجه‌گیری": "conclusion",
    "نتیجه گیری": "conclusion",
    "بحث و نتیجه‌گیری": "conclusion",
    "references": "references",
    "bibliography": "references",
    "works cited": "references",
    "منابع": "references",
    "مراجع": "references",
    "فهرست منابع": "references",
    "appendix": "appendix",
    "appendices": "appendix",
    "پیوست": "appendix",
}
DETECTION_SECTIONS = frozenset({"body", "introduction", "background", "method", "results", "discussion", "conclusion"})
DOI_PATTERN = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Z0-9]+", re.IGNORECASE | re.ASCII)
NUMBERED_HEADING = re.compile(r"^\s*\d+(?:[.٫]\d+)*[.)\-–:]\s*")
CAPTION = re.compile(r"^(?:figure|fig\.?|table|شکل|جدول|نمودار)\s*[\d]+\s*[:.\-–)]", re.IGNORECASE)
PERSIAN_HEADING_TRANSLATION = str.maketrans({"ي": "ی", "ك": "ک"})


def line_blocks(text: str, location: str, page: int | None = None) -> list[SourceBlock]:
    return [SourceBlock(line, location, page) for line in text.splitlines(keepends=True)]


def _heading(line: str) -> tuple[str, str] | None:
    if len(line) > 600:
        return None
    candidate = NUMBERED_HEADING.sub("", line)
    label, _, remainder = candidate.partition(":")
    key = " ".join(label.casefold().translate(PERSIAN_HEADING_TRANSLATION).strip(" .\t").split())
    kind = HEADING_LABELS.get(key)
    if kind and (not remainder.strip() or kind in {"abstract", "keywords"}):
        return kind, label.strip()
    return None


def structure_text(blocks: list[SourceBlock]) -> tuple[str, list[DocumentSection]]:
    raw_text = "".join(block.text for block in blocks)
    first_lines = [block.text.strip() for block in blocks[:20] if block.text.strip()]
    inferred_title = (
        first_lines[0]
        if len(first_lines) > 1 and len(first_lines[0]) <= 160 and not _heading(first_lines[0]) and _heading(first_lines[1])
        else None
    )
    ranges: list[tuple[str, str, str, int | None, int, int]] = []
    active_kind, active_title = "body", ""
    offset = 0
    for block in blocks:
        line = block.text.strip()
        start = offset + len(block.text) - len(block.text.lstrip())
        offset += len(block.text)
        if not line:
            continue
        heading = _heading(line) if block.hint in {"", "heading"} else None
        if heading:
            active_kind, active_title = heading
        elif block.hint == "heading":
            active_kind = "references" if active_kind == "references" else "body"
            active_title = line[:160]
        if block.hint and block.hint != "heading":
            kind, title = block.hint, line[:160] if block.hint == "title" else ""
        elif not ranges and inferred_title == line:
            kind, title = "title", line
        elif CAPTION.match(line):
            kind, title = "caption", ""
        elif line.startswith("> ") or (line.startswith(("«", "“")) and line.endswith(("»", "”"))):
            kind, title = "quote", ""
        else:
            kind, title = active_kind, active_title
        end = start + len(line)
        if ranges and ranges[-1][:2] == (kind, title) and ranges[-1][3] == block.page:
            previous = ranges[-1]
            ranges[-1] = (*previous[:5], end)
        else:
            ranges.append((kind, title, block.location, block.page, start, end))
    sections = [
        DocumentSection(kind, title, location, page, start, end, raw_text[start:end],
                        detect_language(raw_text[start:end]))
        for kind, title, location, page, start, end in ranges
    ]
    return raw_text, sections
