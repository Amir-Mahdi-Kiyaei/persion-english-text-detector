from __future__ import annotations

import json

from src.analysis_agent import AnalysisAgent
from src.inference import ModelBundle
from src.report import render_html
from src.schemas import AnalysisResult


class _RawScorePipeline:
    classes_ = ["human", "ai"]

    def decision_function(self, _texts):
        return [0.8]


ARTICLE = " ".join(
    "A local academic research sample has several sentences about observation, methods, evidence, and analysis."
    for _ in range(12)
)


def _agent(tmp_path) -> AnalysisAgent:
    agent = AnalysisAgent(
        {"minimum_words": 5, "minimum_segment_words": 3, "segment_max_words": 240},
        tmp_path,
    )
    bundle = ModelBundle(
        _RawScorePipeline(),
        {
            "language": "en",
            "model_name": "local-test-model",
            "model_version": "test-1",
            "score_kind": "raw_score",
            "calibration": {"valid": False},
            "thresholds": {
                "ai_threshold": 0.0,
                "uncertainty_margin": 0.15,
                "human_cutoff": -0.15,
                "ai_cutoff": 0.15,
            },
            "validation_scope": "general_domain_experimental",
            "academic_validation_verified": False,
        },
    )
    agent._load_model = lambda _language: bundle
    return agent


def test_research_mode_is_separate_and_disabled_by_default(tmp_path):
    result = _agent(tmp_path).analyze(ARTICLE)

    assert result.research_mode_enabled is False
    assert result.research_predictions == []
    assert result.classification == "inconclusive"
    assert "research_analysis" not in result.to_dict()


def test_research_mode_exposes_experimental_signal_without_changing_official_result(tmp_path):
    result = _agent(tmp_path).analyze(ARTICLE, research_mode=True)

    assert result.research_mode_enabled is True
    assert result.classification == "inconclusive"
    assert result.estimated_ai_probability is None
    assert result.raw_score is None
    assert result.research_status == "available"
    prediction = result.research_predictions[0]
    assert prediction.classification == "ai_like"
    assert prediction.score == 0.8
    assert prediction.score_kind == "raw_score"
    assert prediction.model_name == "local-test-model"
    assert prediction.model_version == "test-1"
    assert prediction.thresholds["ai_cutoff"] == 0.15
    assert prediction.academic_validation_verified is False
    assert prediction.scope_warning

    official = result.to_dict()
    assert official["classification"] == "inconclusive"
    assert "research_analysis" not in official
    opted_in = result.to_dict(include_research=True)
    assert opted_in["classification"] == "inconclusive"
    assert opted_in["research_analysis"]["predictions"][0]["score"] == 0.8
    assert "0.8" not in json.dumps(official)


def test_research_mode_records_model_abstention_reason(tmp_path):
    agent = _agent(tmp_path)
    agent._load_model = lambda _language: ModelBundle(
        _RawScorePipeline(),
        {
            "language": "en",
            "score_kind": "raw_score",
            "calibration": {"valid": False},
            "thresholds": {
                "ai_threshold": 0.8,
                "uncertainty_margin": 0.7,
                "human_cutoff": 0.1,
                "ai_cutoff": 1.5,
            },
            "validation_scope": "general_domain_experimental",
            "academic_validation_verified": False,
        },
    )

    result = agent.analyze(ARTICLE, research_mode=True)
    assert result.research_status == "available"
    assert result.research_predictions[0].classification == "inconclusive"
    assert "عدم‌قطعیت" in result.research_predictions[0].abstention_reason


def test_research_mode_explains_when_input_is_too_short(tmp_path):
    result = _agent(tmp_path).analyze("A short input.", research_mode=True)
    assert result.research_status == "abstained"
    assert "حداقل آزمایشی" in result.research_reason
    assert result.research_predictions == []


def test_official_report_markup_uses_system_font_and_never_names_iranyekan():
    result = AnalysisResult("text", "fa", 20, 5, "analyzed", "inconclusive", None, "none")
    markup = render_html(result)
    assert "Tahoma" in markup
    assert "IRANYekan" not in markup
