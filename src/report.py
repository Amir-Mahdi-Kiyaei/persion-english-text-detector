"""Local reports with explicit text inclusion and redaction controls."""

from __future__ import annotations

import csv
import io
import json
import os
from html import escape
from pathlib import Path
from tempfile import NamedTemporaryFile

from .result_v2 import AnalysisResultV2
from .schemas import AnalysisResult

Report = AnalysisResult | AnalysisResultV2
CLASS_LABELS = {
    "ai_like": "شباهت آماری به نمونه‌های AI",
    "human_like": "شباهت آماری به نمونه‌های انسانی",
    "inconclusive": "نامشخص",
    "unavailable": "در دسترس نیست",
}
PROVENANCE_LABELS = {
    "evidence_found": "شواهد معتبر یافت شد",
    "no_evidence_found": "در دامنه بررسی شواهدی یافت نشد",
    "inconclusive": "نامشخص",
    "not_checked": "بررسی نشده",
}
STATUS_LABELS = {
    "observed": "مشاهده‌شده",
    "not_assessable": "نیازمند داوری",
    "provisional": "ارزیابی مقدماتی",
    "not_checked": "بررسی نشده",
    "unavailable": "در دسترس نیست",
    "insufficient": "متن ناکافی",
    "analyzed": "بررسی شد",
    "model_unavailable": "مدل در دسترس نیست",
    "pending": "در انتظار بازبینی",
    "reviewed": "بازبینی شد",
    "needs_follow_up": "نیازمند پیگیری",
}
SCORE_LABELS = {"raw_score": "امتیاز خام مدل", "calibrated_probability": "احتمال کالیبره‌شده مدل", "none": "بدون امتیاز"}
VALIDATION_LABELS = {
    "unvalidated": "اعتبارسنجی‌نشده", "validated_for_scope": "اعتبارسنجی‌شده در دامنه مشخص",
    "out_of_scope": "خارج از دامنه ارزیابی‌شده",
}
PREDICTION_LABELS = {
    "insufficient_evidence": "شواهد ناکافی / نامشخص", "requires_review": "نیازمند بررسی انسانی",
    "statistical_signal_detected": "نشانه آماری؛ نیازمند بررسی انسانی",
}
EXTRACTION_LABELS = {
    "text_available": "متن قابل استخراج", "partial": "استخراج ناقص",
    "ocr_only": "متن OCR", "no_text": "متن قابل استخراج یافت نشد",
}
CAPABILITIES = {
    "metadata": "متادیتای سند", "c2pa": "C2PA", "exiftool": "ExifTool", "text_watermark": "واترمارک متن",
}
CAPABILITY_STATES = {
    "supported": "قابل بررسی", "not_supported": "پشتیبانی نمی‌شود", "not_checked": "بررسی نشده",
    "detected": "یافت شد", "not_detected": "یافت نشد", "error": "خطای بررسی",
}


def _write(path: str | Path, content: str, encoding: str = "utf-8") -> None:
    destination = Path(path)
    with NamedTemporaryFile(dir=destination.parent, prefix=".article-report-", delete=False) as handle:
        staged = Path(handle.name)
        try:
            handle.write(content.encode(encoding))
            handle.close()
            os.replace(staged, destination)
        finally:
            staged.unlink(missing_ok=True)


def save_json(result: Report, path: str | Path, include_text: bool = False, *, redacted: bool = False) -> None:
    if isinstance(result, AnalysisResultV2):
        data = result.to_dict(include_text, redacted=redacted)
    else:
        data = result.to_dict(include_text=include_text and not redacted)
        if redacted:
            data.pop("source_name", None)
    detection_data = data.get("detection_result", data)
    if isinstance(detection_data, dict):
        detection_data["estimated_ai_probability"] = None
        detection_data["raw_score"] = None
        detection_data["score_kind"] = "none"
        for segment in detection_data.get("segments", []):
            if isinstance(segment, dict):
                segment["score"] = None
                segment["estimated_ai_probability"] = None
                segment["score_kind"] = "none"
    _write(path, json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False))


def _sections(result: Report, redacted: bool) -> list[tuple[str, list[str]]]:
    v2 = result if isinstance(result, AnalysisResultV2) else None
    detection = v2.detection_result if v2 else result
    scientific = [
        STATUS_LABELS.get(detection.status, detection.status),
        CLASS_LABELS.get(
            detection.classification if detection.validation_status == "validated_for_scope" else
            (detection.classification if detection.classification in {"unavailable", "inconclusive"} else "inconclusive"),
            detection.classification,
        ),
        f"زبان · {detection.language}",
        f"واژه‌های بررسی‌شده · {detection.word_count}",
        f"وضعیت اعتبارسنجی · {VALIDATION_LABELS.get(detection.validation_status, detection.validation_status)}",
        f"وضعیت پیش‌بینی · {PREDICTION_LABELS.get(detection.prediction_status, detection.prediction_status)}",
    ]
    if detection.validation_status != "validated_for_scope":
        scientific.append("این نتیجه برای اثبات استفاده از هوش مصنوعی کافی نیست و به بررسی انسانی نیاز دارد.")
    model_validation = detection.model_evaluation_summary or {}
    if model_validation:
        scientific.extend([
            f"مدل · {model_validation.get('model_version') or detection.model_version or 'نامشخص'}",
            f"زبان‌های ارزیابی‌شده · {', '.join(model_validation.get('evaluated_languages', [])) or detection.language}",
            f"دامنه داده ارزیابی · {model_validation.get('evaluation_dataset_scope') or model_validation.get('validation_scope', 'نامشخص')}",
            f"تاریخ نسخه مدل · {str(model_validation.get('trained_at') or 'نامشخص')[:10]}",
            f"آستانه استفاده دانشگاهی · {'ثبت‌شده' if detection.validation_status == 'validated_for_scope' else 'تأیید نشده'}",
        ])
        for item in model_validation.get("validation_limitations", []):
            scientific.append(f"محدودیت مدل · {item}")
    if detection.model_name:
        scientific.append(f"مدل · {detection.model_name} {detection.model_version or ''}".strip())
    sections = [("وضعیت اعتبارسنجی دانشگاهی", scientific)]
    if detection.model_decision:
        decision = detection.model_decision
        sections.insert(0, ("تشخیص مدل", [
            decision.label, decision.detail,
            f"واژه‌های امتیازدار · {decision.words} از {detection.word_count}",
            "امتیاز مدل سهم هوش مصنوعی در نگارش متن را نشان نمی‌دهد و منشأ متن را اثبات نمی‌کند.",
        ]))
    if v2 is None:
        return sections + [
            ("مشاهدات سبک‌شناختی", [json.dumps(item, ensure_ascii=False) for item in detection.linguistic_observations]),
            ("محدودیت‌ها", detection.limitations),
        ]

    details = [
        f"شناسه تحلیل · {v2.analysis_id}", f"SHA-256 · {v2.file_hash}",
        f"قالب · {v2.input_format}", f"استخراج · {EXTRACTION_LABELS.get(v2.extraction_quality, v2.extraction_quality)}",
        f"زمان UTC · {v2.timestamps.get('completed_at', '')}",
        f"نسخه پایپ‌لاین · {v2.pipeline_version} / schema {v2.schema_version}",
    ]
    if v2.source_name and not redacted:
        details.insert(0, v2.source_name)
    if v2.ledger_receipt:
        details.append(f"رسید شواهد · {v2.ledger_receipt['entry_hash']}")
    sections.insert(0, ("مشخصات تحلیل", details))
    provenance = v2.provenance_evidence
    items = [PROVENANCE_LABELS.get(provenance.status, provenance.status)]
    items += [
        f"{CAPABILITIES.get(key, key)} · {CAPABILITY_STATES.get(state, state)}"
        for key, state in provenance.capabilities.items()
    ]
    for evidence in provenance.evidence:
        location = f"{evidence.source_location} · صفحه {evidence.page}" if evidence.page else evidence.source_location
        items.append(f"{evidence.type} · {evidence.tool} {evidence.tool_version} · {location} · {evidence.verification_state}")
        items.append(evidence.interpretation)
        if not redacted and evidence.observed_value:
            items.extend(f"{key} · {value}" for key, value in evidence.observed_value.items())
    sections.insert(1, ("شواهد منشأ", items))
    quality = v2.academic_quality_result
    items = [STATUS_LABELS.get(quality.status, quality.status), f"نسخه الگوی ارزیابی · {quality.rubric_version}"]
    for axis in quality.axes:
        score = f" · {axis.score:g}/{axis.score_range[1]}" if axis.score is not None else ""
        items.extend([f"{axis.name} · {STATUS_LABELS.get(axis.state, axis.state)}{score}", axis.rationale, *axis.evidence])
    sections.append(("ساختار و کیفیت علمی", items))
    if detection.segments:
        segments = []
        for segment in detection.segments:
            segment_classification = segment.classification
            if detection.validation_status != "validated_for_scope" and segment_classification not in {"unavailable", "inconclusive"}:
                segment_classification = "inconclusive"
            classification = CLASS_LABELS.get(segment_classification, segment_classification)
            if segment.model_decision:
                classification = f"{segment.model_decision.label} · {segment.model_decision.detail}"
            row = f"قطعه {segment.segment_id} · {segment.language} · {segment.word_count} واژه · {classification}"
            if segment.limitation:
                row += f" · {segment.limitation}"
            segments.append(row)
        sections.append(("نتایج آماری قطعه‌ها", segments))
    review = [STATUS_LABELS.get(v2.human_review_status, v2.human_review_status)]
    if v2.review_required:
        review.append("بازبینی انسانی لازم است.")
    if v2.review_notes and not redacted:
        review.append(v2.review_notes)
    return sections + [("بازبینی انسانی", review), ("محدودیت‌ها", v2.limitations)]


def save_txt(result: Report, path: str | Path, *, redacted: bool = False) -> None:
    content = ["گزارش تحلیل مقاله"]
    for title, values in _sections(result, redacted):
        content += ["", title, *(f"- {value}" for value in values)]
    _write(path, "\n".join(content) + "\n")


def save_segments_csv(result: Report, path: str | Path, *, redacted: bool = False) -> None:
    detection = result.detection_result if isinstance(result, AnalysisResultV2) else result
    fields = ["segment_id", "language", "word_count", "classification", "validation_status", "prediction_status",
              "score_kind", "score", "estimated_ai_probability", "limitation",
              "model_classification", "model_ai_score", "model_threshold"]
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader()
    for segment in detection.segments:
        row = {field: getattr(segment, field, None) for field in fields}
        row["validation_status"] = detection.validation_status
        row["prediction_status"] = detection.prediction_status
        row["score"] = None
        row["estimated_ai_probability"] = None
        if detection.validation_status != "validated_for_scope" and row["classification"] not in {"unavailable", "inconclusive"}:
            row["classification"] = "inconclusive"
        row["score_kind"] = "none"
        if segment.model_decision:
            row.update(model_classification=segment.model_decision.classification,
                       model_ai_score=segment.model_decision.score, model_threshold=segment.model_decision.threshold)
        for field, value in row.items():
            if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
                row[field] = "'" + value
        writer.writerow(row)
    _write(path, stream.getvalue(), "utf-8-sig")


def render_html(result: Report, *, redacted: bool = False) -> str:
    """Self-contained RTL output for browsers, Qt print preview and PDF."""
    items = []
    for title, values in _sections(result, redacted):
        lines = "<br/>".join(escape(str(line)).replace("\n", "<br/>") for line in values)
        items.append(
            f'<h2 dir="rtl" align="right">{escape(title)}</h2>'
            f'<p dir="rtl" align="right" style="margin: 4px 8px 6px">{lines}</p>'
        )
    return (
        '<!doctype html><html lang="fa" dir="rtl"><head><meta charset="utf-8">'
        '<title>گزارش تحلیل مقاله</title><style>'
        'body {font-family: Tahoma, "Segoe UI", sans-serif; color: #142033; '
        'margin: 28px auto; padding: 0 20px; max-width: 820px; line-height: 1.65; word-wrap: break-word}'
        'h1 {font-size: 24pt; color: #101b2b; margin: 0 0 8px} '
        'h2 {font-size: 14pt; color: #164a96; background-color: #eef3fa; margin: 16px 0 5px; padding: 5px;} '
        'p {font-size: 10pt;} @page {size: A4; margin: 16mm}'
        '</style></head><body dir="rtl" style="text-align: right">'
        '<h1 dir="rtl" align="right">گزارش تحلیل مقاله</h1>'
        f'{"".join(items)}</body></html>'
    )


def save_html(result: Report, path: str | Path, *, redacted: bool = False) -> None:
    _write(path, render_html(result, redacted=redacted))
