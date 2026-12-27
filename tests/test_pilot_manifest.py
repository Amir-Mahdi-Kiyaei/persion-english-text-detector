from __future__ import annotations

import json

from src.pilot_manifest import validate_pilot_import, validate_pilot_manifest, validate_pilot_manifest_file


def draft_manifest():
    return {
        "schema_version": "1.0",
        "pilot_id": "local-draft",
        "status": "draft",
        "purpose": "Plan an engineering demonstration; no real articles are authorized yet.",
        "scope": {"institution": None, "units": [], "disciplines": [], "languages": [], "formats": []},
        "investigator": {"name": None, "contact": None},
        "authorizing_authority": {"status": "not_provided", "name": None, "approval_reference": None},
        "review_contact": {"name": None, "contact": None},
        "data_governance": {
            "source_rights_status": "unknown", "source_license_or_authorization": None,
            "processing_basis_status": "unknown", "consent_status": "unknown",
            "data_handling_agreement_status": "unknown", "retention_days": None,
            "permitted_uses": [], "deletion_policy": "Define a deletion contact and retention period before real use.",
            "reviewer_access": [], "deidentification_required": True,
            "manual_privacy_review_before_import": True,
            "data_location_description": "No real corpus selected.",
        },
        "label_provenance": {
            "allowed_labels": ["human", "ai", "mixed", "unknown"], "human_evidence": None,
            "ai_evidence": None, "mixed_policy": "Use mixed only with verified provenance evidence.",
            "unknown_policy": "Uncertain origin remains unknown and is excluded from binary gold labels.",
            "verified_spans_only": True,
        },
        "review_process": {
            "rubric_version": "1.0", "review_extraction_and_ocr": True,
            "review_provenance_separately": True, "record_disagreement": True,
            "blind_review_when_feasible": True, "escalation_path": "Pending local approval.",
            "second_review_or_appeal_path": "Pending local approval.",
            "no_automatic_punishment_or_grading": True,
        },
        "dataset_separation": {
            "engineering_fixtures_separate": True, "authorized_pilot_corpus_separate": True,
            "sealed_scientific_holdout_separate": True,
            "holdout_untouched_until_final_evaluation": True,
        },
        "approval_checklist": {
            "authority_identity_confirmed": False, "rights_confirmed": False,
            "processing_basis_confirmed": False, "retention_and_deletion_confirmed": False,
            "review_access_confirmed": False, "limitations_disclosed": False,
            "reviewer_training_completed": False, "deletion_contact_confirmed": False,
        },
    }


def test_local_draft_manifest_is_valid_without_claiming_approval(tmp_path):
    path = tmp_path / "pilot.manifest.json"
    path.write_text(json.dumps(draft_manifest()), encoding="utf-8")
    payload, errors = validate_pilot_manifest_file(path)
    assert not errors
    assert payload["status"] == "draft"
    assert payload["authorizing_authority"]["status"] == "not_provided"


def test_approved_pilot_requires_actual_signoff_and_governance_records():
    payload = draft_manifest()
    payload["status"] = "approved"
    payload["investigator"]["contact"] = "private@example.invalid"
    errors = validate_pilot_manifest(payload)
    assert any("authorizing_authority" in message for message in errors)
    assert any("source_rights_status" in message for message in errors)
    assert not any("private@example.invalid" in message for message in errors)


def test_manifest_size_and_bad_json_fail_without_echoing_path(tmp_path):
    path = tmp_path / "very-private-name.json"
    path.write_bytes(b"{not-json")
    payload, errors = validate_pilot_manifest_file(path)
    assert payload is None and errors
    assert all("very-private-name" not in error for error in errors)

    path.write_bytes(b" " * (256 * 1024 + 1))
    payload, errors = validate_pilot_manifest_file(path)
    assert payload is None and "256 KiB" in errors[0]


def approved_manifest():
    payload = draft_manifest()
    payload["status"] = "approved"
    payload["scope"].update({
        "institution": "Synthetic institution", "units": ["Synthetic unit"],
        "disciplines": ["Synthetic field"], "languages": ["fa", "en"],
        "formats": ["txt", "pdf"],
    })
    payload["investigator"] = {"name": "Synthetic investigator", "contact": "investigator@example.invalid"}
    payload["review_contact"] = {"name": "Synthetic reviewer", "contact": "reviewer@example.invalid"}
    payload["authorizing_authority"] = {
        "status": "approved", "name": "Synthetic authority", "approval_reference": "TEST-ONLY",
    }
    payload["data_governance"].update({
        "source_rights_status": "approved", "source_license_or_authorization": "Synthetic test authorization",
        "processing_basis_status": "approved", "consent_status": "not_applicable",
        "data_handling_agreement_status": "not_applicable", "retention_days": 30,
        "permitted_uses": ["Fixture-only validator test"],
    })
    payload["approval_checklist"] = {key: True for key in (
        "authority_identity_confirmed", "rights_confirmed", "processing_basis_confirmed",
        "retention_and_deletion_confirmed", "review_access_confirmed", "limitations_disclosed",
        "reviewer_training_completed", "deletion_contact_confirmed",
    )}
    return payload


def test_pilot_import_preflight_blocks_drafts_before_examining_documents(tmp_path):
    manifest_path = tmp_path / "draft.json"
    manifest_path.write_text(json.dumps(draft_manifest()), encoding="utf-8")
    allowed, errors = validate_pilot_import(manifest_path, [tmp_path / "private-paper.pdf"])
    assert not allowed
    assert errors == ["pilot_import: manifest status must be approved before corpus intake"]


def test_pilot_import_preflight_checks_metadata_and_scope_without_echoing_paths(tmp_path):
    manifest_path = tmp_path / "approved.json"
    manifest_path.write_text(json.dumps(approved_manifest()), encoding="utf-8")
    text_path = tmp_path / "synthetic.txt"
    pdf_path = tmp_path / "synthetic.pdf"
    docx_path = tmp_path / "out-of-scope.docx"
    text_path.write_text("synthetic", encoding="utf-8")
    pdf_path.write_bytes(b"%PDF-synthetic")
    docx_path.write_bytes(b"synthetic")

    allowed, errors = validate_pilot_import(manifest_path, [text_path, pdf_path])
    assert allowed and not errors
    allowed, errors = validate_pilot_import(manifest_path, [docx_path])
    assert not allowed and "format is outside the approved scope" in errors[0]
    assert all(str(tmp_path) not in error for error in errors)


def test_pilot_import_preflight_rejects_missing_or_unsupported_documents(tmp_path):
    manifest_path = tmp_path / "approved.json"
    manifest_path.write_text(json.dumps(approved_manifest()), encoding="utf-8")
    missing = tmp_path / "missing.pdf"
    unsupported = tmp_path / "notes.html"
    unsupported.write_text("synthetic", encoding="utf-8")
    allowed, errors = validate_pilot_import(manifest_path, [missing, unsupported, "\u0000bad-path.txt"])
    assert not allowed
    assert errors == [
        "document 1: file is unavailable", "document 2: unsupported file format",
        "document 3: file is unavailable",
    ]
