"""قراردادهای داده‌ای مستقل از رابط کاربری."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

from .model_decision import ModelDecision


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class TextSegment:
    """یک قطعه از متن که ممکن است مستقل تحلیل شود."""

    segment_id: int
    text: str
    language: str
    word_count: int
    analyzable: bool
    classification: str = "inconclusive"
    score: float | None = None
    score_kind: str = "none"
    estimated_ai_probability: float | None = None
    limitation: str | None = None
    model_decision: ModelDecision | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        if self.model_decision:
            data["model_decision"] = self.model_decision.to_dict()
        return data


@dataclass
class ResearchPrediction:
    """A separate, explicitly opted-in view of the model's experimental signal."""

    segment_id: int
    language: str
    classification: str
    score: float | None
    score_kind: str
    model_name: str | None = None
    model_version: str | None = None
    thresholds: dict[str, float] = field(default_factory=dict)
    validation_scope: str = "unvalidated"
    academic_validation_verified: bool = False
    abstention_reason: str | None = None
    scope_warning: str | None = None


@dataclass
class AnalysisResult:
    """خروجی پایدار Agent برای UI و گزارش‌ها.

    متن کامل ورودی عمداً در این شیء ذخیره نمی‌شود تا گزارش‌ها به‌صورت پیش‌فرض
    حریم خصوصی بیشتری داشته باشند.
    """

    input_type: str
    language: str
    character_count: int
    word_count: int
    status: str
    classification: str
    estimated_ai_probability: float | None
    score_kind: str
    model_name: str | None = None
    model_version: str | None = None
    model_evaluation_summary: dict[str, Any] | None = None
    linguistic_observations: list[dict[str, Any]] = field(default_factory=list)
    segments: list[TextSegment] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    raw_score: float | None = None
    source_name: str | None = None
    timestamp: str = field(default_factory=utc_now_iso)
    validation_status: str = "unvalidated"
    prediction_status: str = "insufficient_evidence"
    research_mode_enabled: bool = False
    research_status: str = "disabled"
    research_reason: str | None = None
    research_predictions: list[ResearchPrediction] = field(default_factory=list)
    model_decision: ModelDecision | None = None

    @property
    def display_classification(self) -> str:
        return self.model_decision.classification if self.model_decision else self.classification

    def to_dict(self, include_text: bool = False, *, include_research: bool = False) -> dict[str, Any]:
        data = {
            key: value for key, value in vars(self).items()
            if key not in {"segments", "research_predictions", "research_mode_enabled", "research_status", "research_reason"}
        }
        data["segments"] = []
        if self.model_decision:
            data["model_decision"] = self.model_decision.to_dict()
        validated = self.validation_status == "validated_for_scope"
        if not validated:
            if data["classification"] in {"ai_like", "human_like"}:
                data["classification"] = "inconclusive"
            data["prediction_status"] = "insufficient_evidence"
            data["estimated_ai_probability"] = None
            data["raw_score"] = None
            data["score_kind"] = "none"
        for segment in self.segments:
            record = segment.to_dict()
            if not include_text:
                record.pop("text")
            if not validated:
                if record["classification"] in {"ai_like", "human_like"}:
                    record["classification"] = "inconclusive"
                record["score"] = None
                record["estimated_ai_probability"] = None
                record["score_kind"] = "none"
            data["segments"].append(record)
        # Research fields are opt-in and remain distinct from official result fields.
        # Normal reports use the default False so the official output stays unchanged.
        if include_research and self.research_mode_enabled:
            data["research_analysis"] = {
                "enabled": True,
                "status": self.research_status,
                "reason": self.research_reason,
                "predictions": [asdict(item) for item in self.research_predictions],
            }
        if self.source_name is None and not include_text:
            data.pop("source_name")
        return data


@dataclass(frozen=True)
class DatasetRecord:
    text: str
    label: str
    language: str
    source: str
    topic_id: str
    document_id: str
    author_or_generator: str = "unknown"
    domain: str = "unknown"

    def to_dict(self) -> dict[str, str | bool]:
        return asdict(self)


@dataclass(frozen=True, kw_only=True)
class AcademicDatasetRecord(DatasetRecord):
    author_id_pseudonymous: str
    discipline: str
    education_level: str
    license: str
    collection_date: str
    generator_family: str
    generator_version: str
    prompt_family: str
    edit_level: str
    human_verified: bool
    source_hash: str
    consent_basis: str
    document_variant: str
    origin_label: str
    label_evidence: str
    assistance_type: str = "not_applicable"
    quality_flags: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, str | bool | list[str]]:
        data = asdict(self)
        data["quality_flags"] = list(self.quality_flags)
        return data

