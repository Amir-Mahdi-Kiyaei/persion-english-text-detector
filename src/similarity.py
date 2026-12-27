"""Opt-in lexical comparison against an authorized, in-memory local corpus."""

from __future__ import annotations

import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from hashlib import blake2b
from threading import RLock

from .document_reader import DocumentReadResult
from .document_structure import DETECTION_SECTIONS, DocumentSection
from .persian_preprocess import ARABIC_TO_PERSIAN
from .utils import WORD_RE


@dataclass(frozen=True)
class CorpusSource:
    source_id: str
    owner_id: str
    label: str
    consent_basis: str
    authorized: bool


@dataclass(frozen=True)
class SimilarityExcerpt:
    location: str
    page: int | None
    start: int
    end: int
    snippet: str | None


@dataclass(frozen=True)
class SimilarityEvidence:
    query: SimilarityExcerpt
    source: SimilarityExcerpt


@dataclass(frozen=True)
class SimilarityMatch:
    document_id: str
    source: CorpusSource
    shared_shingles: int
    query_shingles: int
    source_shingles: int
    query_coverage: float
    jaccard: float
    evidence: tuple[SimilarityEvidence, ...]


@dataclass(frozen=True)
class _Occurrence:
    section: int
    start: int
    end: int


@dataclass(frozen=True)
class _Fingerprint:
    sections: tuple[DocumentSection, ...]
    occurrences: dict[bytes, _Occurrence]


@dataclass(frozen=True)
class _Entry:
    source: CorpusSource
    fingerprint: _Fingerprint


def _shingles(text: str, size: int) -> Iterator[tuple[bytes, int, int]]:
    window: list[tuple[str, int, int]] = []
    for match in WORD_RE.finditer(text):
        token = unicodedata.normalize("NFKC", match.group()).casefold().translate(ARABIC_TO_PERSIAN)
        window.append((token.replace("\u200c", ""), match.start(), match.end()))
        if len(window) < size:
            continue
        payload = "\0".join(token[0] for token in window).encode("utf-8")
        yield blake2b(payload, digest_size=16).digest(), window[0][1], window[-1][2]
        del window[0]


def _excerpt(fingerprint: _Fingerprint, occurrence: _Occurrence, include_snippets: bool) -> SimilarityExcerpt:
    section = fingerprint.sections[occurrence.section]
    return SimilarityExcerpt(
        section.location,
        section.page,
        section.start + occurrence.start,
        section.start + occurrence.end,
        section.text[occurrence.start:occurrence.end] if include_snippets else None,
    )


class LocalSimilarityIndex:
    """Index exact word shingles from explicitly authorized article body sections."""

    def __init__(
        self,
        *,
        shingle_size: int = 5,
        template_texts: Iterable[str] = (),
        max_documents: int = 200,
        max_index_shingles: int = 250_000,
        max_index_characters: int = 10_000_000,
        max_document_windows: int = 50_000,
    ) -> None:
        if not 3 <= shingle_size <= 12 or min(
            max_documents, max_index_shingles, max_index_characters, max_document_windows,
        ) < 1:
            raise ValueError("Invalid similarity index limits.")
        self._shingle_size = shingle_size
        self.max_documents = max_documents
        self.max_index_shingles = max_index_shingles
        self.max_index_characters = max_index_characters
        self.max_document_windows = max_document_windows
        self._templates: set[bytes] = set()
        template_windows = 0
        if isinstance(template_texts, str):
            template_texts = (template_texts,)
        for template in template_texts:
            for shingle, _, _ in _shingles(template, shingle_size):
                template_windows += 1
                if template_windows > max_document_windows:
                    raise ValueError("Template text exceeds its similarity window limit.")
                self._templates.add(shingle)
        self._entries: dict[str, _Entry] = {}
        self._inverse: defaultdict[bytes, set[str]] = defaultdict(set)
        self._size = 0
        self._characters = 0
        self._lock = RLock()

    def _fingerprint(self, document: DocumentReadResult) -> _Fingerprint:
        source_pages = {page.number for page in document.pages if page.source == "text"}
        sections = tuple(
            section for section in document.sections
            if section.kind in DETECTION_SECTIONS and (section.page is None or section.page in source_pages)
        )
        occurrences: dict[bytes, _Occurrence] = {}
        windows = 0
        for index, section in enumerate(sections):
            locations: list[tuple[bytes, int, int]] = []
            template_ranges: list[tuple[int, int]] = []
            for shingle, start, end in _shingles(section.text, self._shingle_size):
                windows += 1
                if windows > self.max_document_windows:
                    raise ValueError("Article body exceeds its similarity window limit.")
                locations.append((shingle, start, end))
                if shingle in self._templates:
                    template_ranges.append((start, end))
            template_index = 0
            for shingle, start, end in locations:
                while template_index < len(template_ranges) and template_ranges[template_index][1] <= start:
                    template_index += 1
                if template_index < len(template_ranges) and template_ranges[template_index][0] < end:
                    continue
                occurrences.setdefault(shingle, _Occurrence(index, start, end))
        return _Fingerprint(sections, occurrences)

    def add(self, document: DocumentReadResult, source: CorpusSource) -> bool:
        """Return False for a duplicate SHA-256 or a body without eligible shingles."""
        if not source.authorized or not all(value.strip() for value in (
            source.source_id, source.owner_id, source.label, source.consent_basis,
        )):
            raise PermissionError("Explicit authorization and a complete corpus source record are required.")
        document_id = document.document_id
        if len(document_id) != 64 or any(digit not in "0123456789abcdef" for digit in document_id):
            raise ValueError("The document must have an ingestion SHA-256 identifier.")
        with self._lock:
            if document_id in self._entries:
                return False
        fingerprint = self._fingerprint(document)
        if not fingerprint.occurrences:
            return False
        with self._lock:
            if document_id in self._entries:
                return False
            size = len(fingerprint.occurrences)
            characters = sum(len(section.text) for section in fingerprint.sections)
            if (
                len(self._entries) >= self.max_documents
                or self._size + size > self.max_index_shingles
                or self._characters + characters > self.max_index_characters
            ):
                raise ValueError("The local similarity index reached its configured capacity.")
            self._entries[document_id] = _Entry(source, fingerprint)
            for shingle in fingerprint.occurrences:
                self._inverse[shingle].add(document_id)
            self._size += size
            self._characters += characters
        return True

    def remove(self, document_id: str) -> bool:
        """Remove an entry and its postings following a consent withdrawal or deletion."""
        with self._lock:
            entry = self._entries.pop(document_id, None)
            if entry is None:
                return False
            for shingle in entry.fingerprint.occurrences:
                documents = self._inverse[shingle]
                documents.remove(document_id)
                if not documents:
                    del self._inverse[shingle]
            self._size -= len(entry.fingerprint.occurrences)
            self._characters -= sum(len(section.text) for section in entry.fingerprint.sections)
        return True

    def search(
        self,
        document: DocumentReadResult,
        *,
        minimum_shared: int = 5,
        minimum_query_coverage: float = 0,
        limit: int = 10,
        include_snippets: bool = True,
    ) -> list[SimilarityMatch]:
        if minimum_shared < 1 or not 0 <= minimum_query_coverage <= 1 or limit < 1:
            raise ValueError("Invalid local similarity search limits.")
        query = self._fingerprint(document)
        query_count = len(query.occurrences)
        if not query_count:
            return []
        hits: Counter[str] = Counter()
        with self._lock:
            for shingle in query.occurrences:
                hits.update(self._inverse.get(shingle, ()))
            hits.pop(document.document_id, None)
            candidates = [(document_id, shared, self._entries[document_id]) for document_id, shared in hits.items()
                          if shared >= minimum_shared and shared / query_count >= minimum_query_coverage]
        candidates.sort(key=lambda candidate: (
            -candidate[1], len(candidate[2].fingerprint.occurrences), candidate[0],
        ))
        results = []
        for document_id, shared, entry in candidates[:limit]:
            target = entry.fingerprint
            target_count = len(target.occurrences)
            evidence = []
            through = (-1, -1)
            for shingle, occurrence in query.occurrences.items():
                target_occurrence = target.occurrences.get(shingle)
                if target_occurrence is None or (occurrence.section, occurrence.start) < through:
                    continue
                evidence.append(SimilarityEvidence(
                    _excerpt(query, occurrence, include_snippets),
                    _excerpt(target, target_occurrence, include_snippets),
                ))
                through = occurrence.section, occurrence.end
                if len(evidence) == 3:
                    break
            results.append(SimilarityMatch(
                document_id, entry.source, shared, query_count, target_count,
                shared / query_count, shared / (query_count + target_count - shared), tuple(evidence),
            ))
        return results
