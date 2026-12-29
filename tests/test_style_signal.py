from types import SimpleNamespace

import pytest

from src import style_signal
from src.analysis_agent import AnalysisAgent
from src.inference import BASELINE_DIGESTS, ModelUnavailable, Prediction
from src.language_detector import detect_language
from src.research_summary import agreement
from src.text_segmentation import segment_text


def test_short_paragraphs_preserve_source_and_language():
    fa = " ".join(["واژه"] * 20)
    text = fa + "\n \n  " + fa + "\n\n" + "word " * 40
    parts = segment_text(text)
    assert [(p.language, p.word_count) for p in parts] == [("fa", 40), ("en", 40)]
    assert all(p.analyzable and p.text in text for p in parts)
    assert detect_language("۱۲۳۴۵،؟") == "unknown"


def test_long_sentences_preserve_boundaries():
    text = "واژه،" * 250 + " پایان.\n\n" + "sentence " * 40
    parts = segment_text(text, max_words=100)
    assert all(p.text in text and p.word_count <= 100 for p in parts)
    assert sum(p.word_count for p in parts) == 291


@pytest.mark.parametrize("word", ["واژه", "word"])
@pytest.mark.parametrize("lengths", [(12, 72, 10), (18, 240), (240, 13), (251,)])
def test_short_edges_share_a_window_without_losing_words(word, lengths):
    text = "\n\n".join(" ".join([word] * n) for n in lengths)
    segments = segment_text(text)
    assert all(35 <= s.word_count <= 240 and s.analyzable for s in segments)
    assert sum(s.word_count for s in segments) == sum(lengths)
    assert all(s.text in text for s in segments)
    assert [w for s in segments for w in s.text.split()] == text.split()


def test_short_foreign_tail_keeps_its_own_language():
    parts = segment_text("متن " * 50 + "\n\n" + "example " * 10)
    assert [(s.language, s.analyzable) for s in parts] == [("fa", True), ("en", False)]


@pytest.mark.parametrize("classification,words,complete,expected", [
    ("ai_like", 60, True, "ai_like"), ("human_like", 60, True, "conflict"),
    ("inconclusive", 120, True, "inconclusive"), ("ai_like", 60, False, "partial"),
])
def test_segment_agreement(classification, words, complete, expected):
    votes = [SimpleNamespace(segment_id=i, language="fa", score=0.5, classification=c)
             for i, c in enumerate(["ai_like", classification])]
    segments = [SimpleNamespace(segment_id=i, word_count=n) for i, n in enumerate([90, words])]
    detection = SimpleNamespace(segments=segments, research_predictions=votes, language="fa", word_count=90 + words)
    assert agreement(detection, complete)[0] == expected


def test_untrusted_expert_is_rejected_before_loading(tmp_path, monkeypatch):
    path = tmp_path / "style_fa.joblib"
    path.write_bytes(b"invalid model")
    monkeypatch.setattr(style_signal, "resource_path", lambda *args: path)
    monkeypatch.setattr(style_signal.joblib, "load", lambda stream: pytest.fail("unverified object"))
    with pytest.raises(ModelUnavailable):
        style_signal.load_expert.__wrapped__("fa")


def test_research_failure_does_not_change_official_result(monkeypatch):
    agent = AnalysisAgent()
    bundle = SimpleNamespace(metadata={"artifact_sha256": BASELINE_DIGESTS["en"]})
    monkeypatch.setattr(agent, "_load_model", lambda lang: bundle)
    monkeypatch.setattr("src.analysis_agent.predict", lambda *args: Prediction("ai_like", .9, "calibrated_probability", .9))
    def missing(lang):
        raise ModelUnavailable("missing")
    monkeypatch.setattr(style_signal, "load_expert", missing)
    text = "word " * 100
    result = agent.analyze(text, research_mode=True)
    assert result.research_predictions[0].abstention_reason == "missing"
    assert result.segments == agent.analyze(text).segments
    assert result.classification == "inconclusive"
    assert "research_analysis" not in result.to_dict()
