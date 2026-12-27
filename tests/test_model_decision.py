import csv
import json
from types import SimpleNamespace

import pytest

from src.application import AnalysisOptions, AnalysisService
from src.document_reader import read_text
from src.model_decision import ModelDecision, summarize
from src.report import render_html, save_segments_csv
from src.result_v2 import analysis_result_from_dict


def test_boundary_and_weighted_threshold():
    assert ModelDecision(.55, .55, 40).classification == "human_like"
    assert ModelDecision(.550001, .55, 40).classification == "ai_like"
    with pytest.raises(ValueError):
        ModelDecision(float("nan"), .55, 40)
    parts = [SimpleNamespace(model_decision=d) for d in (
        ModelDecision(.9, .55, 40), ModelDecision(.3, .56, 120), None,
    )]
    decision = summarize(parts)
    assert decision.words == 160
    assert decision.score == pytest.approx(.45)
    assert decision.threshold == pytest.approx(.5575)
    assert decision.classification == "human_like"
    assert summarize([]) is None


def test_saved_v1_label_is_preserved():
    old = ModelDecision(.49, .55, 61, "Style Ensemble 1.0")
    assert ModelDecision.restore(old.to_dict()) == old


@pytest.mark.parametrize("word,language", [("نمونه", "fa"), ("example", "en")])
def test_default_label_and_reports(word, language, tmp_path):
    from src.paths import resource_path
    from src.style_signal import load_expert
    if not resource_path("models", "persian_detector.joblib").exists():
        pytest.skip("Local public model artifacts not installed")
    options = AnalysisOptions(provenance=False, academic_quality=False)
    service = AnalysisService()
    doc = read_text((word + " ") * 35)
    result = service.analyze_document(doc, options=options)
    detection = result.detection_result
    assert not detection.research_mode_enabled
    assert detection.research_predictions == []
    decision = detection.model_decision
    assert decision.threshold == load_expert(language)["midpoint"]
    assert decision.model == "Style Ensemble 2.0"
    assert decision.label in {"هوش مصنوعی", "انسانی"}
    assert detection.classification == "inconclusive"
    assert decision.label in render_html(result)
    encoded = json.dumps(result.to_dict())
    assert "research_analysis" not in encoded
    restored = analysis_result_from_dict(json.loads(encoded)).detection_result
    assert restored.model_decision == decision == restored.segments[0].model_decision
    output = tmp_path / "result.csv"
    save_segments_csv(result, output)
    with output.open(encoding="utf-8-sig") as stream:
        assert next(csv.DictReader(stream))["model_classification"] == decision.classification
    short = service.analyze_document(read_text((word + " ") * 34), options=options)
    assert short.detection_result.model_decision is None
    assert service.analyze_document(doc, options=AnalysisOptions(detection=False)).detection_result.model_decision is None
    doc.extraction_quality = "partial"
    assert service.analyze_document(doc, options=options).detection_result.model_decision is None
