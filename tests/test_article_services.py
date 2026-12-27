from __future__ import annotations

import csv
import hashlib
import json
import socket
from pathlib import Path
import pytest

from src.analysis_agent import AnalysisAgent
from src.application import AnalysisOptions, AnalysisService
from src.document_reader import read_document, read_text
from src.inference import ModelBundle, ModelUnavailable, load_model
from src.operations import OperationCancelled
from src.provenance import ProvenanceEngine
from src.report import render_html, save_json, save_segments_csv, save_txt
from src.schemas import AnalysisResult, TextSegment


def test_v2_engines_are_independent_and_exclude_reference_text(monkeypatch, tmp_path):
    def network_denied(*_args, **_kwargs):
        pytest.fail("article pipeline attempted a network operation")

    monkeypatch.setattr(socket, "socket", network_denied)
    source = (
        "Publication title\nAbstract: This abstract gives the research context.\n"
        "Introduction\nPrivate body words describe a research question and cite [3].\n"
        "Methods\nThe study used local measurement instruments.\n"
        "References\n[1] Private bibliography. DOI: 10.1234/valid\n[2] DOI: 10.bad/wrong"
    )
    document = read_text(source)
    service = AnalysisService(AnalysisAgent(model_dir=tmp_path))
    phases = []
    result = service.analyze_document(document, options=AnalysisOptions(detection=False), progress=phases.append)
    assert phases == ["provenance", "detection", "academic_quality", "report"]
    assert result.file_hash == hashlib.sha256(source.encode()).hexdigest()
    assert result.detection_result.status == "not_checked"
    assert result.provenance_evidence.status == "not_checked"
    assert "Private bibliography" not in document.detection_text
    axes = {axis.id: axis for axis in result.academic_quality_result.axes}
    assert axes["methods"].state == "observed"
    assert axes["question"].state == "not_assessable"
    assert "unmatched_numeric_citations · 1" in axes["references"].evidence
    assert "doi_syntax_flags · 1" in axes["references"].evidence
    assert result.to_dict()["schema_version"] == "2.1"
    assert result.review_required
    assert "Private body words" not in json.dumps(result.to_dict())


def test_metadata_is_unverified_and_report_redaction_escapes_markup(tmp_path):
    docx = pytest.importorskip("docx")
    path = tmp_path / "private-name.docx"
    word = docx.Document()
    word.core_properties.author = "Unlisted Author"
    word.core_properties.created = word.core_properties.modified
    word.add_paragraph("Private prose in a document with author metadata.")
    word.save(path)
    result = AnalysisService().analyze_document(read_document(path), options=AnalysisOptions(detection=False))
    assert result.provenance_evidence.status == "inconclusive"
    assert all(item.verification_state == "observed_unverified" for item in result.provenance_evidence.evidence)
    assert "Unlisted Author" not in json.dumps(result.to_dict())
    result.review_notes = "<img src='https://example.test/tracking'>"
    assert "<img " not in render_html(result)
    redacted = render_html(result, redacted=True)
    assert "tracking" not in redacted and "private-name" not in redacted
    target = tmp_path / "report.json"
    save_json(result, target, include_text=True, redacted=True)
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["source_name"] is None and payload["review_notes"] == ""
    assert all(item["observed_value"] == {} for item in payload["provenance_evidence"]["evidence"])


def test_segment_text_opt_in_and_csv_with_real_segments(tmp_path):
    result = AnalysisResult("text", "en", 27, 3, "analyzed", "inconclusive", None, "none")
    result.segments.append(TextSegment(1, "private extracted prose", "en", 3, True, limitation="=HYPERLINK()"))
    target = tmp_path / "report.json"
    save_json(result, target)
    assert "private extracted prose" not in target.read_text(encoding="utf-8")
    save_json(result, target, include_text=True)
    assert "private extracted prose" in target.read_text(encoding="utf-8")
    target = tmp_path / "table.csv"
    save_segments_csv(result, target)
    with target.open(encoding="utf-8-sig", newline="") as stream:
        assert list(csv.DictReader(stream))[0]["limitation"] == "'=HYPERLINK()"
    assert b"private extracted prose" not in target.read_bytes()


def test_cancellation_avoids_ledger_commit_and_receipts_link():
    service = AnalysisService()
    document = read_text("A short research article.")
    cancelled = False

    def progress(phase):
        nonlocal cancelled
        cancelled = phase == "academic_quality"

    with pytest.raises(OperationCancelled):
        service.analyze_document(document, progress=progress, cancelled=lambda: cancelled)
    assert not service.ledger.entries
    first = service.analyze_document(document)
    second = service.analyze_document(document)
    assert first.file_hash == second.file_hash
    assert first.analysis_id != second.analysis_id
    assert second.ledger_receipt["previous_hash"] == first.ledger_receipt["entry_hash"]


def test_package_candidate_without_explicit_pin_never_deserializes(monkeypatch, tmp_path):
    model = tmp_path / "english_detector.joblib"
    model.write_bytes(b"untrusted object bytes")
    (tmp_path / "model_metadata.json").write_text(json.dumps({
        "language": "en", "artifact_sha256": hashlib.sha256(model.read_bytes()).hexdigest(),
    }), encoding="utf-8")
    monkeypatch.setattr("src.inference.joblib.load", lambda *_: pytest.fail("untrusted bytes deserialized"))
    with pytest.raises(ModelUnavailable, match="اثر انگشت"):
        load_model("en", tmp_path)


def test_calibration_outside_academic_scope_never_emits_probability(monkeypatch):
    class Pipeline:
        classes_ = ["ai", "human"]

        def predict_proba(self, _):
            return [[0.97, 0.03]]

    settings = {"minimum_words": 3, "minimum_segment_words": 3}
    agent = AnalysisAgent(settings)
    model = ModelBundle(Pipeline(), {
        "score_kind": "calibrated_probability", "calibration": {"valid": True},
        "validation_scope": "general_domain_experimental",
        "evaluation_summary": {"test": {"accuracy": 0.99}},
    })
    monkeypatch.setattr(agent, "_load_model", lambda _language: model)
    result = agent.analyze("The article discusses a simple method and explains the sample.")
    assert result.classification == "inconclusive"
    assert result.validation_status == "out_of_scope"
    assert result.prediction_status == "insufficient_evidence"
    assert result.segments[0].classification == "inconclusive"
    assert result.estimated_ai_probability is None
    assert result.segments[0].estimated_ai_probability is None
    assert result.segments[0].score is None
    assert "test" not in result.model_evaluation_summary


def test_unvalidated_labels_and_scores_are_suppressed_in_all_user_exports(tmp_path):
    segment = TextSegment(1, "private segment words", "en", 4, True, "ai_like", 0.97, "raw_score", 0.97)
    result = AnalysisResult(
        "text", "en", 40, 10, "analyzed", "ai_like", 0.97, "calibrated_probability",
        segments=[segment], raw_score=2.0,
    )
    json_path, text_path, csv_path = (tmp_path / "report.json", tmp_path / "report.txt", tmp_path / "segments.csv")
    save_json(result, json_path, include_text=True)
    save_txt(result, text_path)
    save_segments_csv(result, csv_path)
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["classification"] == "inconclusive"
    assert payload["prediction_status"] == "insufficient_evidence"
    assert payload["estimated_ai_probability"] is None
    assert payload["segments"][0]["classification"] == "inconclusive"
    assert payload["segments"][0]["score"] is None
    assert "0.97" not in text_path.read_text(encoding="utf-8")
    assert "0.97" not in render_html(result)
    row = next(csv.DictReader(csv_path.open(encoding="utf-8-sig")))
    assert row["classification"] == "inconclusive"
    assert row["score"] == ""


def test_optional_native_unsigned_pdf(tmp_path):
    c2pa = pytest.importorskip("c2pa")
    from importlib.metadata import version

    from pypdf import PdfWriter

    from src.provenance import C2PA_VERSION

    if version("c2pa-python") != C2PA_VERSION:
        pytest.skip(f"{c2pa.__name__} SDK version differs from the audited verifier")
    source = tmp_path / "blank.pdf"
    writer = PdfWriter()
    writer.add_blank_page(300, 300)
    writer.write(source)
    result = ProvenanceEngine(enable_c2pa=True).inspect(read_document(source, allow_empty=True))
    assert result.capabilities["c2pa"] == "not_detected"
    assert result.status != "evidence_found"


def test_c2pa_state_mapping_keeps_signatures_and_image_scope_separate():
    from src.provenance import _manifest_observation

    for state in ("valid", "trusted", "invalid"):
        record = _manifest_observation({"manifest": "embedded", "validation_state": state},
                                       "digest", "DOCX image", image=True)
        assert record.confidence_scope == "image_asset"
        assert record.verification_state == state
        assert record.observed_value["trust_chain"] == ("trusted" if state == "trusted" else "unconfirmed")


def test_optional_native_c2pa_signed_tampered_and_untrusted(tmp_path, monkeypatch):
    pytest.importorskip("c2pa")
    from importlib.metadata import version

    from docx import Document
    from src.c2pa_worker import inspect_manifest
    from src.provenance import C2PA_VERSION

    if version("c2pa-python") != C2PA_VERSION:
        pytest.skip("SDK version differs from the audited verifier")
    fixtures = Path(__file__).parent / "fixtures" / "c2pa"
    anchor = fixtures / "test-anchor.pem"
    signed = fixtures / "synthetic-signed.jpg"
    assert inspect_manifest(signed, "image/jpeg")["validation_state"] == "valid"
    trusted = inspect_manifest(signed, "image/jpeg", anchor)
    assert trusted["validation_state"] == "trusted"
    assert "claimSignature.validated" in trusted["validation_codes"]["success"]

    altered = bytearray(signed.read_bytes())
    altered[altered.index(b"\xff\xda") + 128] ^= 1
    tampered = tmp_path / "tampered.jpg"
    tampered.write_bytes(altered)
    assert inspect_manifest(tampered, "image/jpeg", anchor)["validation_state"] == "invalid"

    report = Document()
    report.add_paragraph("A document with a signed illustration.")
    report.add_picture(str(signed))
    target = tmp_path / "image-in-document.docx"
    report.save(target)
    monkeypatch.setenv("ARTICLE_C2PA_TRUST_ANCHORS", str(anchor))
    outcome = ProvenanceEngine(enable_c2pa=True).inspect(read_document(target, inspect_images=True))
    associated = [record for record in outcome.evidence if record.type == "c2pa_manifest"]
    assert associated[0].verification_state == "trusted"
    assert associated[0].confidence_scope == "image_asset"
    assert outcome.status != "evidence_found"
