"""Privacy-preserving validation for local academic-pilot governance manifests."""

from __future__ import annotations

import json
import stat
from collections.abc import Sequence
from pathlib import Path
from typing import Any

MAX_MANIFEST_BYTES = 256 * 1024
ROOT_FIELDS = {
    "schema_version", "pilot_id", "status", "purpose", "scope", "investigator",
    "authorizing_authority", "review_contact", "data_governance", "label_provenance",
    "review_process", "dataset_separation", "approval_checklist",
}
APPROVAL_FIELDS = {
    "authority_identity_confirmed", "rights_confirmed", "processing_basis_confirmed",
    "retention_and_deletion_confirmed", "review_access_confirmed", "limitations_disclosed",
    "reviewer_training_completed", "deletion_contact_confirmed",
}
NESTED_FIELDS = {
    "scope": {"institution", "units", "disciplines", "languages", "formats"},
    "authorizing_authority": {"status", "name", "approval_reference"},
    "investigator": {"name", "contact"},
    "review_contact": {"name", "contact"},
    "data_governance": {
        "source_rights_status", "source_license_or_authorization", "processing_basis_status",
        "consent_status", "data_handling_agreement_status", "retention_days", "permitted_uses",
        "deletion_policy", "reviewer_access", "deidentification_required",
        "manual_privacy_review_before_import", "data_location_description",
    },
    "label_provenance": {
        "allowed_labels", "human_evidence", "ai_evidence", "mixed_policy", "unknown_policy",
        "verified_spans_only",
    },
    "review_process": {
        "rubric_version", "review_extraction_and_ocr", "review_provenance_separately",
        "record_disagreement", "blind_review_when_feasible", "escalation_path",
        "second_review_or_appeal_path", "no_automatic_punishment_or_grading",
    },
    "dataset_separation": {
        "engineering_fixtures_separate", "authorized_pilot_corpus_separate",
        "sealed_scientific_holdout_separate", "holdout_untouched_until_final_evaluation",
    },
    "approval_checklist": APPROVAL_FIELDS,
}


def validate_pilot_manifest(payload: object) -> list[str]:
    """Return field-only errors. Never echo local contacts or document information."""
    errors: list[str] = []
    if not isinstance(payload, dict):
        return ["root: expected an object"]
    unknown = set(payload) - ROOT_FIELDS
    missing = ROOT_FIELDS - set(payload)
    errors.extend(f"root: unsupported field {key}" for key in sorted(unknown))
    errors.extend(f"root: missing field {key}" for key in sorted(missing))
    if payload.get("schema_version") != "1.0":
        errors.append("schema_version: expected 1.0")
    pilot_id = payload.get("pilot_id")
    if not isinstance(pilot_id, str) or not 1 <= len(pilot_id) <= 100:
        errors.append("pilot_id: expected a short local identifier")
    if not _valid_text(payload.get("purpose"), 1, 2000):
        errors.append("purpose: expected a non-empty description")
    status = payload.get("status")
    if not isinstance(status, str) or status not in {"draft", "pending", "approved", "rejected"}:
        errors.append("status: unsupported value")

    objects: dict[str, dict[str, Any]] = {}
    for field, allowed_fields in NESTED_FIELDS.items():
        value = payload.get(field)
        if not isinstance(value, dict):
            errors.append(f"{field}: expected an object")
            objects[field] = {}
            continue
        objects[field] = value
        errors.extend(f"{field}: unsupported field {key}" for key in sorted(set(value) - allowed_fields))
        errors.extend(f"{field}: missing field {key}" for key in sorted(allowed_fields - set(value)))

    scope = objects["scope"]
    if scope.get("institution") is not None and not _valid_text(scope.get("institution"), 0, 300):
        errors.append("scope.institution: expected text or null")
    for key, maximum in (("units", 200), ("disciplines", 200)):
        value = scope.get(key)
        if not isinstance(value, list) or any(not _valid_text(item, 0, maximum) for item in value):
            errors.append(f"scope.{key}: expected a list of short text values")
    if not isinstance(scope.get("languages"), list) or any(
        not isinstance(value, str) or value not in {"fa", "en", "mixed"} for value in scope.get("languages", [])
    ):
        errors.append("scope.languages: unsupported language")
    if not isinstance(scope.get("formats"), list) or any(
        not isinstance(value, str) or value not in {"pdf", "docx", "txt"} for value in scope.get("formats", [])
    ):
        errors.append("scope.formats: unsupported format")

    authority = objects["authorizing_authority"]
    governance = objects["data_governance"]
    investigator = objects["investigator"]
    review_contact = objects["review_contact"]
    checklist = objects["approval_checklist"]
    separation = objects["dataset_separation"]
    review = objects["review_process"]
    labels = objects["label_provenance"]

    if not isinstance(authority.get("status"), str) or authority.get("status") not in {
        "not_provided", "pending", "approved", "rejected", "not_applicable",
    }:
        errors.append("authorizing_authority.status: unsupported value")
    for field in ("source_rights_status", "processing_basis_status", "consent_status", "data_handling_agreement_status"):
        if not isinstance(governance.get(field), str) or governance.get(field) not in {
            "unknown", "pending", "approved", "rejected", "not_applicable",
        }:
            errors.append(f"data_governance.{field}: unsupported value")
    for role, contact in (("investigator", investigator), ("review_contact", review_contact)):
        for field, maximum in (("name", 300), ("contact", 500)):
            value = contact.get(field)
            if value is not None and not _valid_text(value, 0, maximum):
                errors.append(f"{role}.{field}: expected text or null")
    retention = governance.get("retention_days")
    if retention is not None and (type(retention) is not int or not 1 <= retention <= 36500):
        errors.append("data_governance.retention_days: expected an integer between 1 and 36500 or null")
    for field, maximum in (("permitted_uses", 500), ("reviewer_access", 300)):
        values = governance.get(field)
        if not isinstance(values, list) or any(not _valid_text(value, 0, maximum) for value in values):
            errors.append(f"data_governance.{field}: expected a list of text values")
    for field, maximum in (("source_license_or_authorization", 2000), ("deletion_policy", 2000), ("data_location_description", 1000)):
        value = governance.get(field)
        if value is not None and not _valid_text(value, 0, maximum):
            errors.append(f"data_governance.{field}: invalid text")
    allowed_labels = labels.get("allowed_labels")
    if not isinstance(allowed_labels, list) or any(
        not isinstance(value, str) or value not in {"human", "ai", "mixed", "unknown"}
        for value in allowed_labels
    ):
        errors.append("label_provenance.allowed_labels: unsupported label")
    for field, maximum in (("human_evidence", 2000), ("ai_evidence", 2000)):
        value = labels.get(field)
        if value is not None and not _valid_text(value, 0, maximum):
            errors.append(f"label_provenance.{field}: invalid text")
    for field, maximum in (("mixed_policy", 2000), ("unknown_policy", 2000)):
        if not _valid_text(labels.get(field), 1, maximum):
            errors.append(f"label_provenance.{field}: expected a non-empty policy")
    for field, maximum in (("rubric_version", 100), ("escalation_path", 2000), ("second_review_or_appeal_path", 2000)):
        if not _valid_text(review.get(field), 1, maximum):
            errors.append(f"review_process.{field}: expected text")
    if not _valid_text(governance.get("deletion_policy"), 1, 2000):
        errors.append("data_governance.deletion_policy: expected a non-empty policy")
    if not _valid_text(governance.get("data_location_description"), 1, 1000):
        errors.append("data_governance.data_location_description: expected a description")
    for field, value in {**review, **separation, **checklist, **governance, **labels}.items():
        if field in {
            "blind_review_when_feasible", "review_extraction_and_ocr", "review_provenance_separately",
            "record_disagreement", "no_automatic_punishment_or_grading", "verified_spans_only",
            "deidentification_required", "manual_privacy_review_before_import",
            "engineering_fixtures_separate", "authorized_pilot_corpus_separate",
            "sealed_scientific_holdout_separate", "holdout_untouched_until_final_evaluation",
            *APPROVAL_FIELDS,
        } and type(value) is not bool:
            errors.append(f"manifest.{field}: expected a boolean")

    for key in (
        "deidentification_required", "manual_privacy_review_before_import",
    ):
        if governance.get(key) is not True:
            errors.append(f"data_governance.{key}: must be true")
    for key in (
        "engineering_fixtures_separate", "authorized_pilot_corpus_separate",
        "sealed_scientific_holdout_separate", "holdout_untouched_until_final_evaluation",
    ):
        if separation.get(key) is not True:
            errors.append(f"dataset_separation.{key}: must be true")
    if review.get("no_automatic_punishment_or_grading") is not True:
        errors.append("review_process.no_automatic_punishment_or_grading: must be true")
    if review.get("record_disagreement") is not True:
        errors.append("review_process.record_disagreement: must be true")
    if not _has_text(labels.get("unknown_policy")) or labels.get("verified_spans_only") is not True:
        errors.append("label_provenance.unknown_policy: must define uncertain-origin handling")

    if status == "approved":
        if authority.get("status") != "approved" or not _has_text(authority.get("name")) or not _has_text(authority.get("approval_reference")):
            errors.append("authorizing_authority: approved status requires a recorded authority and reference")
        for key in ("source_rights_status", "processing_basis_status"):
            if governance.get(key) != "approved":
                errors.append(f"data_governance.{key}: approval is required")
        if not isinstance(governance.get("consent_status"), str) or governance.get("consent_status") in {
            "unknown", "pending", "rejected",
        }:
            errors.append("data_governance.consent_status: record consent or a non-consent processing basis")
        if governance.get("data_handling_agreement_status") not in {"approved", "not_applicable"}:
            errors.append("data_governance.data_handling_agreement_status: approval or not_applicable is required")
        if not isinstance(governance.get("retention_days"), int) or governance.get("retention_days", 0) <= 0:
            errors.append("data_governance.retention_days: an explicit retention period is required")
        if not governance.get("permitted_uses"):
            errors.append("data_governance.permitted_uses: at least one use must be listed")
        for role, contact in (("investigator", investigator), ("review_contact", review_contact)):
            if not _has_text(contact.get("name")) or not _has_text(contact.get("contact")):
                errors.append(f"{role}: name and contact are required for an approved pilot")
        if not all(checklist.get(key) is True for key in APPROVAL_FIELDS):
            errors.append("approval_checklist: all items must be confirmed before approval")
        if not _has_text(scope.get("institution")) or not scope.get("units") or not scope.get("languages") or not scope.get("formats"):
            errors.append("scope: institution, units, languages and formats must be explicit")
        if not _has_text(governance.get("source_license_or_authorization")):
            errors.append("data_governance.source_license_or_authorization: record the actual authorization")
    return errors


def _has_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _valid_text(value: object, minimum: int, maximum: int) -> bool:
    return isinstance(value, str) and minimum <= len(value) <= maximum


def validate_pilot_manifest_file(path: str | Path) -> tuple[dict[str, Any] | None, list[str]]:
    try:
        content = Path(path).read_bytes()
        if len(content) > MAX_MANIFEST_BYTES:
            return None, ["manifest: exceeds the 256 KiB limit"]
        payload = json.loads(content)
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError):
        return None, ["manifest: unreadable or invalid JSON"]
    errors = validate_pilot_manifest(payload)
    return (payload if not errors else None), errors


def validate_pilot_import(
    manifest_path: str | Path, document_paths: Sequence[str | Path],
) -> tuple[bool, list[str]]:
    """Preflight a proposed pilot corpus using manifest and file metadata only.

    This gate does not open or copy article content and does not verify the truth
    of claimed institutional approvals. Normal desktop analysis is unaffected.
    """
    manifest, errors = validate_pilot_manifest_file(manifest_path)
    if errors or manifest is None:
        return False, ["pilot_import: a valid approved manifest is required", *errors]
    if manifest.get("status") != "approved":
        return False, ["pilot_import: manifest status must be approved before corpus intake"]
    if not document_paths:
        return False, ["pilot_import: provide at least one local document"]

    allowed_formats = set(manifest["scope"]["formats"])
    for index, candidate in enumerate(document_paths, 1):
        path_text = str(candidate)
        path = Path(candidate)
        if path_text.startswith("\\\\"):
            errors.append(f"document {index}: UNC network paths are not allowed")
            continue
        try:
            details = path.lstat()
            if not stat.S_ISREG(details.st_mode) or path.is_symlink() or (
                hasattr(path, "is_junction") and path.is_junction()
            ):
                errors.append(f"document {index}: a regular local file is required")
                continue
        except (OSError, ValueError):
            errors.append(f"document {index}: file is unavailable")
            continue
        file_format = path.suffix.casefold().lstrip(".")
        if file_format not in {"pdf", "docx", "txt"}:
            errors.append(f"document {index}: unsupported file format")
        elif file_format not in allowed_formats:
            errors.append(f"document {index}: format is outside the approved scope")
    return not errors, errors
