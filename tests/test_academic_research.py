from __future__ import annotations

import csv
from dataclasses import replace
import hashlib
import json

import numpy as np
import pytest
from threadpoolctl import threadpool_limits

from src.academic_evaluation import _classification_metrics, select_research_thresholds, threshold_predictions
from src.corpus_split import split_academic_records
from src.dataset_loader import load_academic_dataset
from src.inference import load_model, predict
from src.schemas import AcademicDatasetRecord
from training.evaluate import replay_public_test
from training.train import train_language_model


def _record(index: int, label: str) -> AcademicDatasetRecord:
    topic_tokens = " ".join(f"amber{index}{letter}" for letter in "abcdefghij")
    phrase = (
        "A researcher recorded the sample and checked the method carefully"
        if label == "human" else "Controlled generation produced this draft with a documented prompt trace"
    )
    text = f"{topic_tokens} {topic_tokens} {topic_tokens} {topic_tokens} {phrase} {index}"
    return AcademicDatasetRecord(
        text, label, "en", f"source-{index}", f"topic-{index}", f"doc-{index}-{label}",
        author_id_pseudonymous=f"author-{index}" if label == "human" else "not_applicable",
        discipline="ecology",
        education_level="graduate",
        license="CC0-1.0",
        collection_date="2026-05-01",
        generator_family="not_applicable" if label == "human" else "fixture",
        generator_version="not_applicable" if label == "human" else "1",
        prompt_family="not_applicable" if label == "human" else f"prompt-{index}",
        edit_level="original",
        human_verified=label == "human",
        source_hash=hashlib.sha256(text.encode()).hexdigest(),
        consent_basis="synthetic_test_fixture",
        document_variant="full_article" if label == "human" else "edited",
        origin_label=label,
        label_evidence="author_confirmation" if label == "human" else "controlled_generation",
        assistance_type="original" if label == "human" else "ai_draft",
    )


def _write_records(path, records):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0].to_dict()))
        writer.writeheader()
        writer.writerows(record.to_dict() for record in records)


def _write_manifest(path, data_path, records, language="en"):
    manifest = {
        "schema_version": "1.0",
        "dataset_id": "synthetic-test-fixture",
        "dataset_version": "1",
        "language": language,
        "format": "csv",
        "dataset_sha256": hashlib.sha256(data_path.read_bytes()).hexdigest(),
        "record_count": len(records),
        "owner_group": "test-suite",
        "license_or_authorization": "fixture-only; no real paper or participant data",
        "consent_scope": "software test only",
        "retention_policy": "temporary pytest directory is deleted after the test",
        "authorization_attested": True,
        "created_at": "2026-11-24",
        "source_provenance": [{
            "source_type": "synthetic software fixture",
            "provenance": "created in test code solely to test validators; not an authentic article",
            "license_or_authorization": "fixture-only",
            "consent_scope": "software test only",
        }],
    }
    output = path.with_suffix(".manifest.json")
    output.write_text(json.dumps(manifest), encoding="utf-8")
    return output


def test_connected_group_split_combines_authors_topics_sources_prompts_and_near_duplicates():
    text = "amber berry cherry date elm fig grape hazel iris juniper kiwi lime maple nut oak pine quince rose sage tulip"
    records = [_record(index, label) for index in range(18) for label in ("human", "ai")]
    records[0] = replace(records[0], text=text)
    records[2] = replace(records[2], text=text.removesuffix("tulip") + "umber")
    records[4] = replace(records[4], author_id_pseudonymous=records[2].author_id_pseudonymous)
    records[7] = replace(records[7], prompt_family=records[5].prompt_family)
    split = split_academic_records(records)
    partitions = {record.document_id: name for name, group in split.records.items() for record in group}
    assert len({partitions[record.document_id] for record in records[:8]}) == 1
    assert split.audit["connected_groups"] == 15
    assert split.audit["near_duplicate_pairs"] == 1
    assert split.audit["cross_partition_group_overlap"] == 0
    assert all({record.label for record in group} == {"human", "ai"} for group in split.records.values())


def test_exact_duplicate_with_conflicting_ground_truth_is_rejected():
    records = [_record(index, label) for index in range(18) for label in ("human", "ai")]
    records[1] = replace(records[1], text=records[0].text)
    with pytest.raises(ValueError, match="برچسب متناقض"):
        split_academic_records(records)


def test_generator_family_holdout_is_used_when_four_families_are_available():
    records = []
    for index in range(24):
        family = f"generator-{index // 6}"
        records.append(replace(_record(index, "human"), generator_family="not_applicable"))
        records.append(replace(_record(index, "ai"), generator_family=family))
    split = split_academic_records(records, seed=9)
    family_partitions = {}
    for partition, rows in split.records.items():
        for row in rows:
            if row.label == "ai":
                family_partitions.setdefault(row.generator_family, set()).add(partition)
    assert split.audit["generator_family_holdout"] == "grouped"
    assert all(len(partitions) == 1 for partitions in family_partitions.values())


def test_small_feasible_split_with_single_label_source_groups():
    records = [_record(0, "human"), _record(0, "ai")]
    records.extend(_record(index, "human") for index in (1, 2, 3))
    records.extend(_record(index, "ai") for index in (4, 5, 6))
    result = split_academic_records(records)
    assert all({record.label for record in group} == {"human", "ai"} for group in result.records.values())
    assert sum(map(len, result.records.values())) == len(records)


def test_academic_input_requires_provenance_and_explicit_authorization(tmp_path):
    path = tmp_path / "sample.csv"
    _write_records(path, [replace(_record(1, "human"), consent_basis="unknown"), _record(1, "ai")])
    with pytest.raises(ValueError, match="مبنای استفاده"):
        load_academic_dataset(path, "en")
    with pytest.raises(ValueError, match="مجوز"):
        train_language_model("en", path, tmp_path / "output", academic_corpus=True)
    assert not (tmp_path / "output").exists()


def test_thresholds_enforce_validation_fpr_and_keep_explicit_abstention():
    scores = np.asarray([0.1, 0.4, 0.9, 0.6, 0.61, 0.7, 0.91, 0.99])
    labels = ["human", "human", "human", "ai", "ai", "ai", "ai", "ai"]
    result = select_research_thresholds(scores, labels, 0.0)
    predictions = threshold_predictions(scores, result["human_cutoff"], result["ai_cutoff"])
    assert "ai" not in predictions[:3]
    assert "inconclusive" in predictions
    assert predictions[-1] == "ai"
    endpoint_results = threshold_predictions(
        np.asarray([result["human_cutoff"], result["ai_cutoff"]]), result["human_cutoff"], result["ai_cutoff"],
    )
    assert endpoint_results.tolist() == ["inconclusive", "inconclusive"]


def test_confusion_matrix_uses_all_human_rows_for_false_positive_rate():
    metrics = _classification_metrics(np.asarray([[90, 5, 5], [20, 70, 10]]))
    assert metrics["false_positive_rate_on_human"] == pytest.approx(5 / 100)
    assert metrics["abstention_rate"] == pytest.approx(15 / 200)
    assert metrics["accuracy"] == pytest.approx(160 / 200)
    assert metrics["label_prevalence"] == {"human": 0.5, "ai": 0.5}


@pytest.mark.parametrize(
    ("variant", "calibrated"),
    [("char_logreg", True), ("word_char_logreg", False), ("lexical_gradient_boosting", True)],
)
def test_academic_training_records_research_scope_and_metrics(tmp_path, variant, calibrated):
    path = tmp_path / "cohort.csv"
    directory = tmp_path / "models"
    records = [_record(index, label) for index in range(24) for label in ("human", "ai")]
    _write_records(path, records)
    manifest_path = _write_manifest(tmp_path / "cohort", path, records)
    with threadpool_limits(limits=1):
        metadata = train_language_model(
            "en", path, directory, calibrated=calibrated, academic_corpus=True,
            confirm_authorized=True, maximum_human_fpr=0.0, variant=variant, dataset_manifest=manifest_path,
        )
        model = load_model("en", directory, trusted_sha256=metadata["artifact_sha256"])
        assert predict(model, _record(99, "human").text, "en").score is not None
    assert metadata["validation_scope"] == "academic_research"
    assert metadata["model_card"]["status"] == "pending_independent_validation"
    assert metadata["activation_status"] == "candidate"
    metrics = metadata["evaluation_summary"]
    assert metrics["validation"]["false_positive_rate_on_human"] == 0.0
    assert metrics["majority_class_baseline"]["test"]["training_majority_class"] in {"human", "ai"}
    assert metrics["majority_class_baseline"]["test"]["abstention_rate"] == 0.0
    assert "abstention_rate" in metrics["test"]
    assert metrics["test"]["confidence_intervals"]["state"] == "estimated"
    if calibrated:
        assert len(metrics["test"]["calibration"]["reliability_bins"]) == 10
    assert metrics["test"]["subgroups"]["document_variant"].keys() == {"edited", "full_article"}
    artifact = directory / "english_detector.joblib"
    assert hashlib.sha256(artifact.read_bytes()).hexdigest() == metadata["artifact_sha256"]
    assert artifact.read_bytes() == (directory / "en_pipeline.joblib").read_bytes()
    model_metadata = (directory / "model_metadata.json").read_text(encoding="utf-8")
    assert json.loads(model_metadata)["languages"]["en"] == metadata
    assert str(path) not in model_metadata
    candidate_registry = json.loads((directory / "model_registry.json").read_text(encoding="utf-8"))
    assert candidate_registry["models"]["en"]["activation_status"] == "candidate"
    assert candidate_registry["models"]["en"]["sha256"] == metadata["artifact_sha256"]
    evaluation_dir = directory / "evaluation"
    assert {"run.json", "metrics.csv", "reliability.csv", "report.md", "report.html"} <= {
        item.name for item in evaluation_dir.iterdir()
    }
    assert str(path) not in (evaluation_dir / "run.json").read_text(encoding="utf-8")
    if calibrated:
        assert "<svg" in (evaluation_dir / "report.html").read_text(encoding="utf-8")


def test_public_replay_and_domain_shift_compare_frozen_public_model(tmp_path):
    public_data = tmp_path / "public.csv"
    public_dir = tmp_path / "reference"
    _write_records(public_data, [_record(index, label) for index in range(36) for label in ("human", "ai")])
    public = train_language_model("en", public_data, public_dir, calibrated=True)
    replay = replay_public_test("en", str(public_dir), str(public_data), None, public["artifact_sha256"])
    assert replay["test"]["n"] == public["evaluation_summary"]["counts"]["test"]
    assert "abstention_rate" in replay["test"]
    with pytest.raises(ValueError, match="SHA-256"):
        replay_public_test("en", str(public_dir), str(public_data), "f" * 64, public["artifact_sha256"])

    academic_data = tmp_path / "academic.csv"
    academic_records = [
        _record(index, label) for index in range(100, 124) for label in ("human", "ai")
    ]
    _write_records(academic_data, academic_records)
    manifest_path = _write_manifest(tmp_path / "academic", academic_data, academic_records)
    metadata = train_language_model(
        "en", academic_data, tmp_path / "study", academic_corpus=True,
        confirm_authorized=True, maximum_human_fpr=0.05,
        public_model_dir=public_dir, public_model_sha256=public["artifact_sha256"],
        dataset_manifest=manifest_path,
    )
    compared = metadata["public_model_comparison"]
    assert compared["evaluation_scope"] == "public_to_academic_research_shift"
    assert compared["test"]["n"] == metadata["evaluation_summary"]["test"]["n"]
    assert compared["artifact_sha256"] == public["artifact_sha256"]
