"""Offline, evidence-based checks for the observable structure of an article."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from .operations import Cancellation, check_cancelled
from .result_v2 import AcademicQualityResult, RubricAxis
from .utils import count_words

if TYPE_CHECKING:
    from .document_reader import DocumentReadResult


@dataclass(frozen=True)
class AcademicRubric:
    version: str = "1.0"
    discipline: str = "general"
    education_level: str = "unspecified"
    article_type: str = "research_article"
    required_sections: tuple[str, ...] = ("abstract", "introduction", "method", "results", "conclusion", "references")
    abstract_word_range: tuple[int, int] = (80, 300)
    long_sentence_words: int = 45


class AcademicEvaluatorProvider(Protocol):
    def evaluate(self, document: DocumentReadResult, rubric: AcademicRubric,
                 cancelled: Cancellation | None = None) -> AcademicQualityResult: ...


DOI = re.compile(r"\b10\.\d{4,9}/[-._;()/:a-z0-9]+", re.IGNORECASE | re.ASCII)
DOI_CANDIDATE = re.compile(r"(?:\bdoi\s*:\s*|(?:https?://)?(?:dx\.)?doi\.org/)(\S+)", re.IGNORECASE)
CITATIONS = re.compile(r"\[\s*(\d{1,4}(?:\s*[,،;–-]\s*\d{1,4})*)\s*\]")
REFERENCE_NUMBER = re.compile(r"^\s*(?:\[(\d{1,4})\]|(\d{1,4})[.)])\s+", re.MULTILINE)
SENTENCE_END = re.compile(r"(?<=[.!?؟])\s+|\n+")
AXES = {
    "abstract": ("عنوان و چکیده", "Title and abstract"),
    "question": ("پرسش پژوهش", "Research question"),
    "theory": ("چارچوب نظری", "Theoretical framework"),
    "methods": ("روش‌شناسی", "Methodology"),
    "argument": ("استدلال و نتیجه‌گیری", "Argument and conclusion"),
    "structure": ("ساختار مقاله", "Article structure"),
    "clarity": ("نگارش و خوانایی", "Writing and clarity"),
    "references": ("ارجاع‌ها و منابع", "Citations and references"),
}


def evaluate_quality(
    document: DocumentReadResult,
    rubric: AcademicRubric | None = None,
    *,
    language: str = "fa",
    provider: AcademicEvaluatorProvider | None = None,
    cancelled: Cancellation | None = None,
) -> AcademicQualityResult:
    """Treat structural observations as provisional and allow an explicit local provider."""
    check_cancelled(cancelled)
    rubric = rubric or AcademicRubric()
    if provider is not None:
        outcome = provider.evaluate(document, rubric, cancelled)
        check_cancelled(cancelled)
        outcome.status = "provisional"
        return outcome

    english = language == "en"

    def localized(fa: str, en: str) -> str:
        return en if english else fa

    limitations = [
        localized("این بررسی قاعده‌محور و مقدماتی است. اعتبار علمی و صحت منابع به داوری نیاز دارد.",
                  "These rule-based observations are provisional. Scientific validity and source accuracy require review."),
        localized("ارزیاب معنایی محلی پیکربندی نشده است.", "A local semantic evaluator has not been configured."),
    ]
    if not document.raw_text.strip():
        limitations.append(localized("متن استخراج‌شده برای بررسی کیفیت در دسترس نیست.",
                                     "Extracted text is unavailable for quality checks."))
        return AcademicQualityResult("unavailable", rubric.version, limitations=limitations)
    complete_extraction = document.extraction_quality == "text_available"
    if not complete_extraction:
        limitations.append(localized("استخراج ناقص است و بخش‌های شناسایی‌نشده ممکن است در سند وجود داشته باشند.",
                                     "Extraction was incomplete. Undetected sections may still exist in the document."))

    by_kind: dict[str, list] = {}
    for section in document.sections:
        by_kind.setdefault(section.kind, []).append(section)

    def axis(key: str, state: str, fa: str, en: str, evidence: list[str] | None = None,
             score: int | None = None) -> RubricAxis:
        return RubricAxis(AXES[key][int(english)], state, localized(fa, en), evidence or [],
                          score if complete_extraction else None, id=key)

    def count_evidence(kind: str, count: int) -> str:
        return f"{kind} · {count}"

    abstract = by_kind.get("abstract", [])
    abstract_words = sum(count_words(section.text) for section in abstract)
    title_present = bool(by_kind.get("title"))
    abstract_in_range = rubric.abstract_word_range[0] <= abstract_words <= rubric.abstract_word_range[1]
    abstract_score = int(title_present) + int(abstract_in_range)
    axes = [
        axis("abstract", "observed", "وجود عنوان و طول چکیده با الگوی انتخاب‌شده بررسی شد.",
             "Title presence and abstract length were checked against the selected rubric.",
             [count_evidence("title", int(title_present)), count_evidence("abstract_words", abstract_words)], abstract_score),
        axis("question", "not_assessable", "وضوح و اهمیت پرسش پژوهش به بررسی معنایی نیاز دارد.",
             "Research question clarity and relevance require semantic review."),
        axis("theory", "not_assessable", "تناسب و کفایت چارچوب نظری به داوری تخصصی نیاز دارد.",
             "Theoretical fit and coverage require subject expertise."),
        axis("methods", "observed" if by_kind.get("method") else "not_assessable",
             "شناسایی بخش روش یک نشانه ساختاری است. طراحی پژوهش و تکرارپذیری به داوری نیاز دارد.",
             "Methods section detection is a structural observation. Study design and reproducibility require review.",
             [count_evidence("methods", len(by_kind.get("method", [])))]),
        axis("argument", "not_assessable", "پشتیبانی داده‌ها از ادعاها و نتیجه‌گیری به داوری نیاز دارد.",
             "Reviewers must judge whether data support the claims and conclusions."),
    ]
    found = [kind for kind in rubric.required_sections if by_kind.get(kind)]
    missing = [kind for kind in rubric.required_sections if kind not in found]
    if rubric.required_sections:
        axes.append(axis("structure", "observed", "بخش‌های شناسایی‌شده با الگوی مقاله مقایسه شدند.",
                         "Recognized sections were compared with the article profile.",
                         [f"✓ {kind}" for kind in found] + [f"— {kind}" for kind in missing],
                         2 if not missing else int(bool(found))))
    else:
        axes.append(axis("structure", "not_assessable", "بخش الزامی در الگوی مقاله تعیین نشده است.",
                         "The selected profile has no required sections."))

    body = document.detection_text
    sentences = [count_words(part) for part in SENTENCE_END.split(body) if part.strip()]
    long_sentences = sum(size > rubric.long_sentence_words for size in sentences)
    axes.append(axis("clarity", "observed" if sentences else "not_assessable",
                     "تعداد جمله‌های بلند یک سرنخ برای بازبینی نگارشی است.",
                     "Long sentence counts are a surface-level editing cue.",
                     [count_evidence("sentences", len(sentences)), count_evidence("long_sentences", long_sentences)]))
    check_cancelled(cancelled)

    numbers: set[int] = set()
    for match in CITATIONS.finditer(body):
        for part in re.split(r"[,،;]", match.group(1)):
            endpoints = [int(value) for value in re.findall(r"\d+", part)]
            if len(endpoints) == 2 and 0 <= endpoints[1] - endpoints[0] <= 100:
                numbers.update(range(endpoints[0], endpoints[1] + 1))
            else:
                numbers.update(endpoints)
    references = "\n".join(section.text for section in by_kind.get("references", []))
    reference_numbers = {int(brackets or plain) for brackets, plain in REFERENCE_NUMBER.findall(references)}
    mismatches = numbers - reference_numbers if reference_numbers else set()
    doi_candidates = [match.group(1).rstrip(".,؛،") for match in DOI_CANDIDATE.finditer(references)]
    invalid_doi = sum(DOI.fullmatch(value) is None for value in doi_candidates)
    axes.append(axis("references", "observed", "قالب DOI و تطابق شماره ارجاع‌ها در فهرست شماره‌دار بررسی شد.",
                     "DOI syntax and consistency against numbered bibliography entries were inspected.",
                     [count_evidence("numeric_citations", len(numbers)),
                      count_evidence("numbered_references", len(reference_numbers)),
                      count_evidence("unmatched_numeric_citations", len(mismatches)) if reference_numbers else
                      localized("تطابق عددی قابل سنجش نبود.", "Numeric matching was unavailable."),
                      count_evidence("doi_candidates", len(doi_candidates)),
                      count_evidence("doi_syntax_flags", invalid_doi)]))
    return AcademicQualityResult("provisional", rubric.version, axes, limitations)
