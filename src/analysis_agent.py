"""Orchestrator سبک و قابل تست برای تحلیل متن."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .features import descriptive_features
from .inference import ModelUnavailable, load_model, predict
from .language_detector import detect_language_by_override
from .model_decision import ModelDecision, summarize
from .narrative import reconsider
from .operations import Cancellation, check_cancelled
from .paths import resource_path
from .schemas import AnalysisResult, ResearchPrediction, TextSegment
from .text_segmentation import segment_text
from .utils import count_words, load_settings


class AnalysisAgent:
    def __init__(self, settings: dict[str, Any] | None = None, model_dir: str | Path | None = None) -> None:
        self.settings = settings or load_settings()
        configured_dir = Path(model_dir or self.settings.get("model_dir", "models"))
        self.model_dir = configured_dir if configured_dir.is_absolute() else resource_path(configured_dir)

    def analyze(
        self,
        text: str,
        input_type: str = "text",
        source_name: str | None = None,
        language_override: str = "auto",
        *,
        cancelled: Cancellation | None = None,
        research_mode: bool = False,
    ) -> AnalysisResult:
        check_cancelled(cancelled)
        raw_text = text or ""
        language = detect_language_by_override(raw_text, language_override)
        word_count = count_words(raw_text)
        observations = [descriptive_features(raw_text, language)] if raw_text.strip() else []
        limitations: list[str] = [
            "این ابزار منشأ متن را اثبات نمی‌کند و نباید به‌تنهایی مبنای تصمیم تنبیهی باشد.",
            "مشاهدات سبک‌شناختی نشانه قطعی تولید با هوش مصنوعی نیستند.",
        ]
        base_kwargs = dict(
            input_type=input_type,
            language=language,
            character_count=len(raw_text),
            word_count=word_count,
            model_name=None,
            model_version=None,
            model_evaluation_summary=None,
            linguistic_observations=observations,
            limitations=limitations,
            source_name=source_name,
            research_mode_enabled=bool(research_mode),
            research_status="pending" if research_mode else "disabled",
        )
        research_predictions: list[ResearchPrediction] | None = [] if research_mode else None

        def finish_research(reason: str | None = None) -> None:
            if not research_mode:
                return
            found_signal = bool(research_predictions and any(item.score is not None for item in research_predictions))
            base_kwargs["research_predictions"] = research_predictions or []
            base_kwargs["research_status"] = "available" if found_signal else "abstained"
            base_kwargs["research_reason"] = reason if not found_signal else None

        if not raw_text.strip() or language == "unknown":
            limitations.append("زبان یا متن برای تحلیل مشخص نیست.")
            finish_research("متن خالی است یا زبان آن قابل تشخیص نیست.")
            return AnalysisResult(status="insufficient", classification="inconclusive", estimated_ai_probability=None, score_kind="none", **base_kwargs)
        minimum_words = int(self.settings.get("minimum_words", 35))
        if word_count < minimum_words:
            limitations.append(f"متن کمتر از آستانه آزمایشی {minimum_words} واژه است؛ شواهد کافی نیست.")
            finish_research(f"تعداد واژه‌ها کمتر از حداقل آزمایشی {minimum_words} است.")
            return AnalysisResult(status="insufficient", classification="inconclusive", estimated_ai_probability=None, score_kind="none", **base_kwargs)
        if language == "mixed":
            limitations.append("متن چندزبانه است و نتیجه هر قطعه باید جداگانه بازبینی شود.")
            limitations.append("نتیجه هر قطعه فقط در دامنه اعتبارسنجی مدل آن زبان قابل تفسیر است.")
            segments = self._analyze_segments(
                raw_text, language, cancelled=cancelled, research_predictions=research_predictions,
            )
            finish_research("برای هیچ قطعه‌ای خروجی امتیازدار از مدل در دسترس نبود.")
            return AnalysisResult(status="analyzed", classification="inconclusive", estimated_ai_probability=None, score_kind="none", segments=segments, model_decision=summarize(segments), **base_kwargs)
        if language not in {"fa", "en"}:
            limitations.append("مدل مستقلی برای این زبان وجود ندارد.")
            finish_research("برای زبان تشخیص‌داده‌شده مدل محلی مستقلی موجود نیست.")
            return AnalysisResult(status="model_unavailable", classification="unavailable", estimated_ai_probability=None, score_kind="none", **base_kwargs)
        try:
            bundle = self._load_model(language)
        except ModelUnavailable as exc:
            limitations.append(str(exc))
            limitations.append("در حال حاضر فقط آمار توصیفی نمایش داده می‌شود؛ از مدل فارسی/انگلیسی زبان دیگر استفاده نمی‌شود.")
            finish_research(str(exc))
            return AnalysisResult(status="model_unavailable", classification="unavailable", estimated_ai_probability=None, score_kind="none", **base_kwargs)
        segments = self._analyze_segments(
            raw_text, language, bundle=bundle, cancelled=cancelled, research_predictions=research_predictions,
            auto_language=language_override not in {"fa", "en"},
        )
        valid = [segment for segment in segments if segment.analyzable and segment.limitation is None]
        if not valid:
            limitations.append(next((s.limitation for s in segments if s.limitation), "قطعه‌ای برای ارزیابی موجود نبود."))
            finish_research("هیچ قطعه‌ای قابل امتیازدهی نبود.")
            return AnalysisResult(status="insufficient", classification="inconclusive", estimated_ai_probability=None, score_kind="none", segments=segments, **base_kwargs)
        metadata = bundle.metadata
        validated = metadata.get("academic_validation_verified") is True
        scope = str(metadata.get("validation_scope") or "unvalidated")
        validation_status = (
            "validated_for_scope" if validated
            else "out_of_scope" if scope in {"general_domain_experimental", "public_text_benchmark"}
            else "unvalidated"
        )
        if not validated:
            limitations.append("مدل برای مقاله دانشگاهی اعتبارسنجی نشده است. نتایج قطعه‌ها آزمایشی هستند.")
        if any(segment.score_kind == "raw_score" for segment in valid):
            limitations.append("عدد خام مدل مقیاس طبقه‌بند است و نباید به صورت درصد تفسیر شود.")
        selected = valid[0] if len(segments) == len(valid) == 1 and validated else None
        decision = summarize(segments)
        if language == "fa" and not validated:
            decision = reconsider(raw_text, decision, segments, limitations)
        if len(segments) > 1 and decision and decision.model != "Narrative FA 1.0":
            limitations.append("برچسب سند از میانگین وزنی امتیاز قطعه‌ها به دست می‌آید و اعتبارسنجی دانشگاهی ندارد.")
        finish_research("امتیازی برای نمایش جزئیات پژوهشی در دسترس نبود.")
        registry_entry = {}
        if not validated and metadata.get("artifact_sha256"):
            try:
                from .model_registry import load_registry

                registered = load_registry()["models"].get(language, {})
                if registered.get("sha256") == metadata.get("artifact_sha256"):
                    registry_entry = registered
            except (KeyError, TypeError, ValueError):
                registry_entry = {}
        registry_scope = str(registry_entry.get("training_dataset_version", "")).split(";")[0]
        card = metadata.get("model_card") if isinstance(metadata.get("model_card"), dict) else {}
        base_kwargs.update(
            model_name=metadata.get("model_name"),
            model_version=metadata.get("model_version"),
            model_evaluation_summary={
                "validation_scope": scope,
                "academic_validation_verified": validated,
                "model_version": metadata.get("model_version"),
                "trained_at": metadata.get("trained_at"),
                "evaluated_languages": [language],
                "evaluation_run_id": metadata.get("evaluation_run_id"),
                "evaluation_dataset_scope": metadata.get("data_card", {}).get("dataset_id")
                if isinstance(metadata.get("data_card"), dict)
                else (registry_scope or "local public benchmark snapshot" if metadata.get("dataset_path") else "not recorded"),
                "deployment_threshold_status": "approved" if validated else "not approved",
                "validation_limitations": (
                    card.get("limitations", []) if card else registry_entry.get("limitations", [
                        "برای مقاله دانشگاهی اعتبارسنجی مستقل انجام نشده است."
                    ])
                ),
            },
            validation_status=validation_status,
            prediction_status=(
                "statistical_signal_detected" if selected and selected.classification != "inconclusive"
                else "requires_review" if validated
                else "insufficient_evidence"
            ),
        )
        return AnalysisResult(
            status="analyzed",
            model_decision=decision,
            classification=selected.classification if selected else "inconclusive",
            estimated_ai_probability=selected.estimated_ai_probability if selected else None,
            score_kind=selected.score_kind if selected else "none",
            raw_score=selected.score if selected and selected.score_kind == "raw_score" else None,
            segments=segments,
            **base_kwargs,
        )

    def _load_model(self, language: str):
        trusted = self.settings.get("trusted_model_hashes", {})
        approved = self.settings.get("academic_model_metadata_hashes", {})
        return load_model(
            language,
            self.model_dir,
            trusted_sha256=trusted.get(language) if isinstance(trusted, dict) else None,
            approved_academic_metadata_sha256=approved.get(language) if isinstance(approved, dict) else None,
        )

    def _analyze_segments(
        self,
        text: str,
        language: str,
        bundle=None,
        cancelled: Cancellation | None = None,
        research_predictions: list[ResearchPrediction] | None = None,
        auto_language: bool = True,
    ) -> list[TextSegment]:
        segments = segment_text(
            text,
            max_words=int(self.settings.get("segment_max_words", 240)),
            min_words=int(self.settings.get("minimum_segment_words", 35)),
        )
        result: list[TextSegment] = []
        bundles = {language: bundle} if bundle is not None else {}
        for segment in segments:
            check_cancelled(cancelled)
            segment_language = segment.language if auto_language else language
            output = TextSegment(segment.segment_id, segment.text, segment_language, segment.word_count, segment.analyzable)
            if not segment.analyzable:
                output.limitation = "قطعه کوتاه است و نتیجه آن نامشخص نگه داشته شد."
                if research_predictions is not None:
                    research_predictions.append(ResearchPrediction(
                        segment.segment_id, segment_language, "inconclusive", None, "none",
                        abstention_reason=output.limitation,
                    ))
            else:
                try:
                    if segment_language not in {"fa", "en"}:
                        raise ModelUnavailable("زبان این قطعه یکدست یا قابل تشخیص نیست.")
                    if segment_language not in bundles:
                        try:
                            bundles[segment_language] = self._load_model(segment_language)
                        except ModelUnavailable:
                            bundles[segment_language] = None
                    selected = bundles[segment_language]
                    if selected is None:
                        raise ModelUnavailable(f"مدل مستقل {segment_language} برای این قطعه موجود نیست.")
                    prediction = predict(selected, segment.text, segment_language)
                    metadata = selected.metadata
                    in_domain = metadata.get("academic_validation_verified") is True
                    output.classification = prediction.classification if in_domain else "inconclusive"
                    if in_domain:
                        output.score = prediction.score
                        output.score_kind = prediction.score_kind
                        output.estimated_ai_probability = prediction.estimated_ai_probability
                    try:
                        from .style_signal import refine
                        prediction, metadata = refine(selected, segment.text, segment_language, prediction)
                        if prediction.score_kind == "ensemble_score":
                            output.model_decision = ModelDecision(
                                prediction.score, metadata["thresholds"]["ai_threshold"], segment.word_count,
                                f"Style Ensemble {metadata['model_version']}",
                            )
                    except Exception as exc:
                        reason = str(exc) if isinstance(exc, ModelUnavailable) else "اجرای مدل مکمل ناموفق بود."
                        output.limitation = reason
                        if research_predictions is not None:
                            research_predictions.append(ResearchPrediction(
                                segment.segment_id, segment_language, "unavailable", None, "none",
                                abstention_reason=reason,
                            ))
                        result.append(output)
                        check_cancelled(cancelled)
                        continue
                    if research_predictions is not None:
                        thresholds = metadata.get("thresholds", {})
                        safe_thresholds: dict[str, float] = {}
                        if isinstance(thresholds, dict):
                            for key in ("human_cutoff", "ai_cutoff", "ai_threshold", "uncertainty_margin"):
                                try:
                                    value = float(thresholds[key])
                                except (KeyError, TypeError, ValueError):
                                    continue
                                if value == value and abs(value) != float("inf"):
                                    safe_thresholds[key] = value
                        abstention = None
                        if prediction.classification == "inconclusive":
                            abstention = "امتیاز در بازه عدم‌قطعیت آستانه‌های مدل قرار گرفته است."
                        research_predictions.append(ResearchPrediction(
                            segment.segment_id,
                            segment_language,
                            prediction.classification,
                            prediction.score,
                            prediction.score_kind,
                            str(metadata.get("model_name")) if metadata.get("model_name") else None,
                            str(metadata.get("model_version")) if metadata.get("model_version") else None,
                            safe_thresholds,
                            str(metadata.get("validation_scope") or "unvalidated"),
                            in_domain,
                            abstention,
                            None if in_domain else "مدل برای دامنه مقاله دانشگاهی اعتبارسنجی نشده؛ سیگنال رسمی همچنان نامشخص است.",
                        ))
                except ModelUnavailable as exc:
                    output.classification = "unavailable"
                    output.limitation = str(exc)
                    if research_predictions is not None:
                        research_predictions.append(ResearchPrediction(
                            segment.segment_id, segment_language, "unavailable", None, "none",
                            abstention_reason=str(exc),
                        ))
            check_cancelled(cancelled)
            result.append(output)
        return result

