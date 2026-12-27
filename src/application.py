"""Coordinate independent article engines without a UI or network dependency."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass
from time import monotonic
from uuid import uuid4

from .academic_quality import AcademicEvaluatorProvider, AcademicRubric, evaluate_quality
from .analysis_agent import AnalysisAgent
from .document_reader import DocumentReadResult
from .language_detector import detect_language_by_override
from .operations import Cancellation, check_cancelled
from .provenance import EvidenceLedger, ProvenanceEngine
from .result_v2 import AcademicQualityResult, AnalysisResultV2, ProvenanceResult
from .schemas import AnalysisResult, utc_now_iso
from .utils import count_words


@dataclass(frozen=True)
class AnalysisOptions:
    provenance: bool = True
    detection: bool = True
    academic_quality: bool = True
    research_mode: bool = False


class AnalysisService:
    def __init__(
        self,
        agent: AnalysisAgent | None = None,
        *,
        provenance: ProvenanceEngine | None = None,
        rubric: AcademicRubric | None = None,
        academic_provider: AcademicEvaluatorProvider | None = None,
        ledger: EvidenceLedger | None = None,
    ) -> None:
        self.agent = agent or AnalysisAgent()
        limit = int(self.agent.settings.get("max_file_size_mb", 10)) * 1024 * 1024
        self.provenance = provenance or ProvenanceEngine(max_bytes=limit)
        self.rubric = rubric
        self.academic_provider = academic_provider
        self.ledger = ledger or EvidenceLedger()

    def analyze_document(
        self,
        document: DocumentReadResult,
        language_override: str = "auto",
        options: AnalysisOptions = AnalysisOptions(),
        progress: Callable[[str], None] | None = None,
        cancelled: Cancellation | None = None,
    ) -> AnalysisResultV2:
        started_at, clock = utc_now_iso(), monotonic()
        analysis_id = str(uuid4())

        def advance(phase: str) -> None:
            check_cancelled(cancelled)
            if progress:
                progress(phase)

        advance("provenance")
        provenance = self.provenance.inspect(document, cancelled) if options.provenance else ProvenanceResult()
        advance("detection")
        text = document.detection_text
        if options.detection and text.strip():
            detection = self.agent.analyze(
                text, document.input_type, document.source_name, language_override,
                cancelled=cancelled, research_mode=options.research_mode,
            )
            if document.extraction_quality != "text_available":
                detection.model_decision = None
                detection.classification = "inconclusive"
                detection.estimated_ai_probability = None
                detection.raw_score = None
                detection.score_kind = "none"
                detection.prediction_status = "insufficient_evidence"
                for segment in detection.segments:
                    if segment.score_kind == "calibrated_probability":
                        segment.score = segment.estimated_ai_probability = None
                        segment.score_kind = "none"
                detection.limitations.append("استخراج کامل نبود و نتیجه کلی سبک متن نامشخص است.")
        else:
            detection = AnalysisResult(
                document.input_type, detect_language_by_override(text, language_override),
                len(text), count_words(text), "insufficient" if options.detection else "not_checked",
                "inconclusive" if options.detection else "unavailable", None, "none",
                source_name=document.source_name,
                limitations=["متن اصلی قابل تحلیل استخراج نشد. متن OCR وارد طبقه‌بند نمی‌شود."]
                if options.detection else [],
            )
        advance("academic_quality")
        quality = evaluate_quality(
            document, self.rubric, provider=self.academic_provider, cancelled=cancelled,
        ) if options.academic_quality else AcademicQualityResult()
        advance("report")
        model_versions = {detection.language: detection.model_version} if detection.model_version else {}
        limitations = list(dict.fromkeys([
            *document.warnings, *provenance.limitations, *detection.limitations, *quality.limitations,
            "برای تصمیم دانشگاهی، گزارش و سند اصلی باید به‌صورت انسانی بازبینی شوند.",
        ]))
        language_by_section = [
            {"kind": item.kind, "language": item.language, "location": item.location, "page": item.page,
             "start": item.start, "end": item.end, "word_count": count_words(item.text)}
            for item in document.sections
        ]
        check_cancelled(cancelled)
        completed_at = utc_now_iso()
        entry = self.ledger.append(analysis_id, document.file_hash, completed_at, provenance)
        return AnalysisResultV2(
            document_id=document.document_id,
            file_hash=document.file_hash,
            input_format=document.input_type,
            extraction_quality=document.extraction_quality,
            language_by_section=language_by_section,
            provenance_evidence=provenance,
            detection_result=detection,
            academic_quality_result=quality,
            limitations=limitations,
            review_required=True,
            model_versions=model_versions,
            timestamps={"started_at": started_at, "completed_at": completed_at},
            source_name=document.source_name,
            analysis_id=analysis_id,
            duration_seconds=monotonic() - clock,
            page_count=document.page_count,
            ledger_receipt=asdict(entry),
        )
