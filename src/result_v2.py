"""Versioned document analysis and evidence records."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal

from .schemas import AnalysisResult, ResearchPrediction, TextSegment, utc_now_iso
from .model_decision import ModelDecision

PIPELINE_VERSION = "2.3.0"
ProvenanceState = Literal["evidence_found", "no_evidence_found", "inconclusive", "not_checked"]


@dataclass(frozen=True)
class EvidenceRecord:
    type: str
    tool: str
    tool_version: str
    source_location: str
    observed_value: dict[str, object]
    verification_state: str
    interpretation: str
    confidence_scope: str
    raw_artifact_hash: str
    page: int | None = None
    timestamp: str = field(default_factory=utc_now_iso)


@dataclass
class ProvenanceResult:
    status: ProvenanceState = "not_checked"
    evidence: list[EvidenceRecord] = field(default_factory=list)
    capabilities: dict[str, str] = field(default_factory=dict)
    limitations: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class RubricAxis:
    name: str
    state: str
    rationale: str
    evidence: list[str] = field(default_factory=list)
    score: float | None = None
    score_range: tuple[int, int] = (0, 2)
    id: str = ""


@dataclass
class AcademicQualityResult:
    status: str = "not_checked"
    rubric_version: str = "1.0"
    axes: list[RubricAxis] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)


@dataclass
class AnalysisResultV2:
    document_id: str
    file_hash: str
    input_format: str
    extraction_quality: str
    language_by_section: list[dict[str, object]]
    provenance_evidence: ProvenanceResult
    detection_result: AnalysisResult
    academic_quality_result: AcademicQualityResult
    limitations: list[str]
    review_required: bool
    model_versions: dict[str, str]
    timestamps: dict[str, str]
    source_name: str | None = None
    pipeline_version: str = PIPELINE_VERSION
    schema_version: str = "2.1"
    analysis_id: str = ""
    human_review_status: str = "pending"
    review_notes: str = ""
    duration_seconds: float | None = None
    page_count: int | None = None
    ledger_receipt: dict[str, object] | None = None

    def to_dict(self, include_text: bool = False, *, redacted: bool = False, include_research: bool = False) -> dict:
        data = {
            "schema_version": self.schema_version,
            "pipeline_version": self.pipeline_version,
            "analysis_id": self.analysis_id,
            "document_id": self.document_id,
            "file_hash": self.file_hash,
            "input_format": self.input_format,
            "source_name": self.source_name,
            "extraction_quality": self.extraction_quality,
            "language_by_section": self.language_by_section,
            "provenance_evidence": asdict(self.provenance_evidence),
            "detection_result": self.detection_result.to_dict(
                include_text=include_text and not redacted, include_research=include_research,
            ),
            "academic_quality_result": asdict(self.academic_quality_result),
            "limitations": self.limitations,
            "review_required": self.review_required,
            "model_versions": self.model_versions,
            "timestamps": self.timestamps,
            "human_review_status": self.human_review_status,
            "review_notes": self.review_notes,
            "duration_seconds": self.duration_seconds,
            "page_count": self.page_count,
            "ledger_receipt": self.ledger_receipt,
        }
        if redacted:
            data["source_name"] = None
            data["review_notes"] = ""
            data["language_by_section"] = [
                {key: value for key, value in section.items() if key != "title"}
                for section in self.language_by_section
            ]
            data["detection_result"].pop("source_name", None)
            for evidence in data["provenance_evidence"]["evidence"]:
                evidence["observed_value"] = {}
        return data


def analysis_result_from_dict(data: dict[str, object]) -> AnalysisResultV2:
    """Rebuild a privacy-minimized persisted result without restoring article text."""
    detection_data = data.get("detection_result")
    detection_data = detection_data if isinstance(detection_data, dict) else {}
    segments: list[TextSegment] = []
    for raw in detection_data.get("segments", []):
        if not isinstance(raw, dict):
            continue
        fields = {key: raw[key] for key in TextSegment.__dataclass_fields__ if key in raw and key != "text"}
        fields["text"] = ""
        fields["model_decision"] = ModelDecision.restore(raw.get("model_decision"))
        try:
            segments.append(TextSegment(**fields))
        except (TypeError, ValueError):
            continue
    detection_fields = {
        key: detection_data[key] for key in AnalysisResult.__dataclass_fields__
        if key in detection_data and key not in {"segments", "research_predictions"}
    }
    detection_fields["segments"] = segments
    detection_fields["model_decision"] = ModelDecision.restore(detection_data.get("model_decision"))
    research_data = detection_data.get("research_analysis")
    research_data = research_data if isinstance(research_data, dict) else {}
    research_predictions: list[ResearchPrediction] = []
    for raw in research_data.get("predictions", []):
        if not isinstance(raw, dict):
            continue
        try:
            thresholds = raw.get("thresholds", {})
            research_predictions.append(ResearchPrediction(**{
                **{key: raw[key] for key in ResearchPrediction.__dataclass_fields__ if key in raw},
                "thresholds": dict(thresholds) if isinstance(thresholds, dict) else {},
            }))
        except (TypeError, ValueError):
            continue
    detection_fields.update(
        research_mode_enabled=bool(research_data.get("enabled", False)),
        research_status=str(research_data.get("status", "disabled")),
        research_reason=research_data.get("reason") if isinstance(research_data.get("reason"), str) else None,
        research_predictions=research_predictions,
    )
    detection = AnalysisResult(**detection_fields)

    provenance_data = data.get("provenance_evidence")
    provenance_data = provenance_data if isinstance(provenance_data, dict) else {}
    evidence = []
    for raw in provenance_data.get("evidence", []):
        if not isinstance(raw, dict):
            continue
        try:
            evidence.append(EvidenceRecord(**{
                key: raw[key] for key in EvidenceRecord.__dataclass_fields__ if key in raw
            }))
        except (TypeError, ValueError):
            continue
    provenance = ProvenanceResult(
        status=str(provenance_data.get("status", "not_checked")),
        evidence=evidence,
        capabilities=dict(provenance_data.get("capabilities", {})),
        limitations=list(provenance_data.get("limitations", [])),
    )

    academic_data = data.get("academic_quality_result")
    academic_data = academic_data if isinstance(academic_data, dict) else {}
    axes = []
    for raw in academic_data.get("axes", []):
        if not isinstance(raw, dict):
            continue
        try:
            axis_data = {key: raw[key] for key in RubricAxis.__dataclass_fields__ if key in raw}
            if isinstance(axis_data.get("score_range"), list):
                axis_data["score_range"] = tuple(axis_data["score_range"])
            axes.append(RubricAxis(**axis_data))
        except (TypeError, ValueError):
            continue
    academic = AcademicQualityResult(
        status=str(academic_data.get("status", "not_checked")),
        rubric_version=str(academic_data.get("rubric_version", "1.0")),
        axes=axes,
        limitations=list(academic_data.get("limitations", [])),
    )

    return AnalysisResultV2(
        document_id=str(data.get("document_id", "")),
        file_hash=str(data.get("file_hash", "")),
        input_format=str(data.get("input_format", "text")),
        extraction_quality=str(data.get("extraction_quality", "no_text")),
        language_by_section=list(data.get("language_by_section", [])),
        provenance_evidence=provenance,
        detection_result=detection,
        academic_quality_result=academic,
        limitations=list(data.get("limitations", [])),
        review_required=bool(data.get("review_required", True)),
        model_versions=dict(data.get("model_versions", {})),
        timestamps=dict(data.get("timestamps", {})),
        source_name=data.get("source_name") if isinstance(data.get("source_name"), str) else None,
        pipeline_version=str(data.get("pipeline_version", PIPELINE_VERSION)),
        schema_version=str(data.get("schema_version", "2.0")),
        analysis_id=str(data.get("analysis_id", "")),
        human_review_status=str(data.get("human_review_status", "pending")),
        review_notes=str(data.get("review_notes", "")),
        duration_seconds=data.get("duration_seconds"),
        page_count=data.get("page_count") if isinstance(data.get("page_count"), int) else None,
        ledger_receipt=data.get("ledger_receipt") if isinstance(data.get("ledger_receipt"), dict) else None,
    )
