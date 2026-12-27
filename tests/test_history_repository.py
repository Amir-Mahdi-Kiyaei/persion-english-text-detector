from __future__ import annotations

import sqlite3
import json

import pytest

from src.history_repository import HistoryRepository, HistoryRepositoryError
from src.result_v2 import (
    AcademicQualityResult,
    AnalysisResultV2,
    EvidenceRecord,
    ProvenanceResult,
    RubricAxis,
)
from src.schemas import AnalysisResult, TextSegment


def result(*, filename: str = r"C:\private\student-1\article.txt", language: str = "en",
           completed: str = "2026-11-10T12:00:00+00:00", analysis_id: str = "analysis-123") -> AnalysisResultV2:
    detection = AnalysisResult(
        "txt", language, 92, 15, "analyzed", "inconclusive", None, "none",
        source_name=filename,
        segments=[TextSegment(1, "FULL PRIVATE ARTICLE TEXT", language, 15, True)],
    )
    return AnalysisResultV2(
        document_id="a" * 64,
        file_hash="a" * 64,
        input_format="txt",
        extraction_quality="text_available",
        language_by_section=[{"kind": "body", "language": language, "title": "Private section title"}],
        provenance_evidence=ProvenanceResult(
            "evidence_found",
            [EvidenceRecord("metadata", "reader", "1", "document properties", {"author": "Example"},
                            "observed_unverified", "Context only", "file metadata", "b" * 64)],
        ),
        detection_result=detection,
        academic_quality_result=AcademicQualityResult(
            "provisional", "1.0", [RubricAxis("Methods", "observed", "Section label found", ["Methods"], id="methods")],
        ),
        limitations=["Human review required"],
        review_required=True,
        model_versions={"en": "test-model"},
        timestamps={"started_at": "2026-11-10T11:59:00+00:00", "completed_at": completed},
        source_name=filename,
        analysis_id=analysis_id,
        page_count=8,
        ledger_receipt={"entry_hash": "c" * 64},
    )


def test_history_reopens_text_free_record_and_persists_review(tmp_path):
    path = tmp_path / "history.sqlite3"
    repo = HistoryRepository(path)
    record_id = repo.add(result(), 2.75)
    raw_database = path.read_bytes()
    assert b"FULL PRIVATE ARTICLE TEXT" not in raw_database
    assert b"student-1" not in raw_database
    assert b"private" not in raw_database
    repo.close()

    reopened = HistoryRepository(path)
    record = reopened.get(record_id)
    assert record is not None
    assert record.filename == "article.txt"
    assert record.page_count == 8
    assert record.result.detection_result.segments[0].text == ""
    assert record.result.source_name == "article.txt"
    assert reopened.update_review(record_id, "reviewed", "Reviewed without retaining the source text")
    assert reopened.get(record_id).result.review_notes == "Reviewed without retaining the source text"
    with sqlite3.connect(path) as connection:
        created, updated = connection.execute("SELECT created_at,updated_at FROM history WHERE id=?", (record_id,)).fetchone()
    assert updated != created
    assert reopened.metrics() == {"total": 1, "review": 0, "average_duration": 2.75}
    reopened.close()


def test_history_add_is_idempotent_for_retried_analysis_delivery(tmp_path):
    repo = HistoryRepository(tmp_path / "history.sqlite3")
    first = result()
    original_id = repo.add(first, 2.75)
    retried_id = repo.add(result(), 99.0)
    assert retried_id == original_id
    assert repo.count() == 1
    assert repo.get(original_id).duration_seconds == 2.75
    repo.close()


def test_history_filters_search_sort_and_selective_deletion(tmp_path):
    repo = HistoryRepository(tmp_path / "history.sqlite3")
    old_id = repo.add(result(filename="old-fa.txt", language="fa", completed="2026-10-01T00:00:00+00:00",
                             analysis_id="analysis-old"), 1.5)
    new_id = repo.add(result(filename="new-en.txt", language="en", completed="2026-11-10T00:00:00+00:00",
                             analysis_id="analysis-new"), 2.0)

    assert [item.id for item in repo.list_records(language="fa")] == [old_id]
    assert [item.id for item in repo.list_records(date_from="2026-11-01", date_to="2026-11-30")] == [new_id]
    assert [item.id for item in repo.list_records(search="new-en")] == [new_id]
    assert repo.count(status="pending_review") == 2
    assert repo.update_review(new_id, "follow_up", "Check citations")
    assert [item.id for item in repo.list_records(status="follow_up")] == [new_id]
    assert repo.count(search="%") == 0
    assert repo.delete([old_id, old_id]) == 1
    assert repo.count() == 1
    assert repo.delete_all() == 1
    assert repo.count() == 0
    repo.close()


def test_schema_migrates_from_version_one(tmp_path):
    path = tmp_path / "old.sqlite3"
    connection = sqlite3.connect(path)
    connection.executescript("""
        CREATE TABLE history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            filename TEXT NOT NULL DEFAULT '',
            file_hash TEXT NOT NULL,
            input_format TEXT NOT NULL,
            language TEXT NOT NULL,
            detection_status TEXT NOT NULL,
            provenance_status TEXT NOT NULL,
            review_status TEXT NOT NULL,
            duration_seconds REAL,
            result_json TEXT NOT NULL
        );
        PRAGMA user_version=1;
    """)
    connection.close()

    repo = HistoryRepository(path)
    with sqlite3.connect(path) as check:
        assert check.execute("PRAGMA user_version").fetchone()[0] == 4
        columns = {row[1] for row in check.execute("PRAGMA table_info(history)")}
    assert {"academic_status", "page_count", "updated_at", "analysis_id"} <= columns
    repo.close()


def test_schema_three_redacts_legacy_unvalidated_predictions(tmp_path):
    path = tmp_path / "legacy.sqlite3"
    payload = result().to_dict(include_text=False)
    detection = payload["detection_result"]
    detection.pop("validation_status", None)
    detection.pop("prediction_status", None)
    detection["classification"] = "ai_like"
    detection["estimated_ai_probability"] = 0.97
    detection["score_kind"] = "calibrated_probability"
    detection["segments"][0].update({
        "classification": "ai_like", "score": 0.97,
        "estimated_ai_probability": 0.97, "score_kind": "calibrated_probability",
    })
    connection = sqlite3.connect(path)
    connection.executescript("""
        CREATE TABLE history (
            id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL,
            filename TEXT NOT NULL DEFAULT '', file_hash TEXT NOT NULL, input_format TEXT NOT NULL,
            language TEXT NOT NULL, detection_status TEXT NOT NULL, provenance_status TEXT NOT NULL,
            review_status TEXT NOT NULL, duration_seconds REAL, result_json TEXT NOT NULL,
            academic_status TEXT NOT NULL DEFAULT 'not_checked', page_count INTEGER, updated_at TEXT
        );
        PRAGMA user_version=2;
    """)
    connection.execute(
        "INSERT INTO history(created_at,filename,file_hash,input_format,language,detection_status,provenance_status,review_status,result_json) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        ("2026-11-10T12:00:00+00:00", "article.txt", "a" * 64, "txt", "en", "ai_like", "not_checked", "pending",
         json.dumps(payload)),
    )
    connection.commit()
    connection.close()

    repo = HistoryRepository(path)
    record = repo.list_records()[0]
    assert record.detection_status == "inconclusive"
    assert record.result.detection_result.validation_status == "unvalidated"
    assert record.result.detection_result.classification == "inconclusive"
    assert record.result.detection_result.estimated_ai_probability is None
    assert record.result.detection_result.segments[0].score is None
    repo.close()


def test_schema_four_migration_rolls_back_atomically_on_write_failure(tmp_path):
    path = tmp_path / "migration-rollback.sqlite3"
    connection = sqlite3.connect(path)
    connection.executescript("""
        CREATE TABLE history (
            id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL,
            filename TEXT NOT NULL DEFAULT '', file_hash TEXT NOT NULL, input_format TEXT NOT NULL,
            language TEXT NOT NULL, detection_status TEXT NOT NULL, provenance_status TEXT NOT NULL,
            review_status TEXT NOT NULL, duration_seconds REAL, result_json TEXT NOT NULL,
            academic_status TEXT NOT NULL DEFAULT 'not_checked', page_count INTEGER, updated_at TEXT
        );
        CREATE TRIGGER block_analysis_id BEFORE UPDATE OF analysis_id ON history
        BEGIN SELECT RAISE(ABORT, 'forced migration failure'); END;
        PRAGMA user_version=3;
    """)
    connection.execute(
        "INSERT INTO history(created_at,filename,file_hash,input_format,language,detection_status,"
        "provenance_status,review_status,result_json) VALUES(?,?,?,?,?,?,?,?,?)",
        ("2026-11-10T12:00:00+00:00", "article.txt", "a" * 64, "txt", "en", "inconclusive", "not_checked",
         "pending", json.dumps(result().to_dict(include_text=False))),
    )
    connection.commit()
    connection.close()

    with pytest.raises(HistoryRepositoryError):
        HistoryRepository(path)
    with sqlite3.connect(path) as check:
        assert check.execute("PRAGMA user_version").fetchone()[0] == 3
        columns = {row[1] for row in check.execute("PRAGMA table_info(history)")}
        assert "analysis_id" not in columns


def test_corrupt_report_returns_safe_error(tmp_path):
    path = tmp_path / "corrupt.sqlite3"
    repo = HistoryRepository(path)
    record_id = repo.add(result())
    with sqlite3.connect(path) as connection:
        connection.execute("UPDATE history SET result_json=? WHERE id=?", ("{broken", record_id))
    with pytest.raises(HistoryRepositoryError, match="قابل بازیابی نیست"):
        repo.get(record_id)
    repo.close()
