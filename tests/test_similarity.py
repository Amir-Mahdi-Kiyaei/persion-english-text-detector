from __future__ import annotations

from dataclasses import replace

import pytest

from src.document_reader import read_document, read_text
from src.similarity import CorpusSource, LocalSimilarityIndex
from tests.test_document_ingestion import _pdf_fixture

SOURCE = CorpusSource("archive-entry-27", "owner-4", "نسخهٔ مجاز مقاله", "review-consent-2", True)


def test_requires_authorization_deduplicates_and_removes():
    index = LocalSimilarityIndex(shingle_size=3)
    source = read_text("The local academic test uses independent pilot data to compare the two groups.")
    query = read_text("The local academic test uses independent pilot data to compare the two groups. Query extension.")
    with pytest.raises(PermissionError):
        index.add(source, replace(SOURCE, authorized=False))
    with pytest.raises(PermissionError):
        index.add(source, replace(SOURCE, consent_basis=" "))
    assert index.search(query) == []
    assert index.add(source, SOURCE)
    assert not index.add(source, SOURCE)
    assert index.search(source) == []
    [match] = index.search(query)
    assert match.document_id == source.document_id
    assert match.source == SOURCE
    assert match.shared_shingles < match.query_shingles
    assert match.jaccard == pytest.approx(match.query_coverage)
    assert match.evidence[0].source.snippet in source.raw_text
    assert index.remove(source.document_id)
    assert not index.remove(source.document_id)
    assert index.search(query) == []


def test_body_ignores_bibliographies_captions_quotes_and_supplied_templates():
    boilerplate = "This standard form is used by every faculty committee."
    bibliography = "An unrelated extensive reference entry for academic literature samples."
    quote = "The extensive published quotation belongs to the cited source."
    caption = "The labels shown here are copied from the figure illustration."
    index = LocalSimilarityIndex(shingle_size=4, template_texts=[boilerplate])
    source = read_text(
        f"Introduction\n{boilerplate}\nTree growth measured inside experimental greenhouses.\n"
        f"> {quote}\nTable 1: {caption}\nReferences:\n{bibliography}"
    )
    query = read_text(
        f"Introduction\n{boilerplate}\nHistorical archives compare early railway reports.\n"
        f"> {quote}\nTable 1: {caption}\nReferences:\n{bibliography}"
    )
    assert index.add(source, SOURCE)
    assert index.search(query, minimum_shared=1) == []


def test_finds_persian_word_variant_and_returns_exact_offsets():
    source = read_text("گزارش پژوهشي درباره نمونه داده آزمايشگاه در دانشگاه كيهان.")
    query = read_text("گزارش پژوهشی درباره نمونه داده آزمایشگاه در دانشگاه کیهان. پیوست مستقل.")
    index = LocalSimilarityIndex(shingle_size=3)
    assert index.add(source, SOURCE)
    [match] = index.search(query)
    for evidence in match.evidence:
        assert evidence.query.snippet == query.raw_text[evidence.query.start:evidence.query.end]
        assert evidence.source.snippet == source.raw_text[evidence.source.start:evidence.source.end]
    [redacted] = index.search(query, include_snippets=False)
    assert all(item.source.snippet is None and item.query.snippet is None for item in redacted.evidence)
    assert not index.search(query, minimum_query_coverage=1)


def test_source_page_is_retained(tmp_path):
    pdf = tmp_path / "comparison-source.pdf"
    _pdf_fixture(pdf)
    source = read_document(pdf)
    index = LocalSimilarityIndex(shingle_size=3)
    assert index.add(source, SOURCE)
    query = read_text("Introduction\nLeft-column text.\nRight-column text.\nA different conclusion.")
    [match] = index.search(query, minimum_shared=3)
    assert match.evidence[0].source.page == 1
    assert match.evidence[0].source.location == "page:1"


def test_capacity_limits_keep_existing_entries_intact():
    source = read_text("The calibration documents compare outcomes over one season.")
    query = read_text("The calibration documents compare outcomes over one season. New context.")
    index = LocalSimilarityIndex(shingle_size=3, max_documents=1)
    assert index.add(source, SOURCE)
    with pytest.raises(ValueError, match="capacity"):
        index.add(query, SOURCE)
    assert index.search(query, minimum_shared=1)[0].document_id == source.document_id
    assert index.remove(source.document_id)
    assert index.add(query, SOURCE)
    bounded = LocalSimilarityIndex(shingle_size=3, max_document_windows=1)
    with pytest.raises(ValueError, match="window"):
        bounded.add(source, SOURCE)
