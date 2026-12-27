"""Small, local SQLite repository for privacy-minimized analysis history."""

from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from threading import RLock
from typing import Any

from .paths import user_data_path
from .result_v2 import AnalysisResultV2, analysis_result_from_dict
from .schemas import utc_now_iso

CURRENT_SCHEMA_VERSION = 4
MAX_SEARCH_LENGTH = 200
MAX_PAGE_SIZE = 200
REVIEW_STATES = {"pending", "reviewed", "follow_up"}
STATUS_FILTERS = {
    "pending_review": ("review_status", "pending"),
    "reviewed": ("review_status", "reviewed"),
    "follow_up": ("review_status", "follow_up"),
    "ai_like": ("detection_status", "ai_like"),
    "human_like": ("detection_status", "human_like"),
    "inconclusive": ("detection_status", "inconclusive"),
    "unavailable": ("detection_status", "unavailable"),
    "evidence_found": ("provenance_status", "evidence_found"),
    "no_evidence_found": ("provenance_status", "no_evidence_found"),
}


class HistoryRepositoryError(RuntimeError):
    """Database operation failed; messages intentionally omit database content."""


@dataclass(frozen=True)
class HistoryRecord:
    id: int
    created_at: str
    filename: str
    file_hash: str
    input_format: str
    language: str
    detection_status: str
    provenance_status: str
    academic_status: str
    review_status: str
    duration_seconds: float | None
    page_count: int | None
    result: AnalysisResultV2


def default_database_path() -> Path:
    """Return a per-user data location outside the source checkout."""
    return user_data_path("analysis_history.sqlite3", create=False)


def _date_value(value: str | date | None, name: str) -> str | None:
    if value is None or value == "":
        return None
    try:
        return (value if isinstance(value, date) else date.fromisoformat(str(value))).isoformat()
    except ValueError as exc:
        raise ValueError(f"{name} باید به قالب YYYY-MM-DD باشد.") from exc


class HistoryRepository:
    """Persistent metadata and structured reports; never stores source text/files/paths."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else default_database_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        try:
            self._connection = sqlite3.connect(self.path, timeout=5, isolation_level="IMMEDIATE")
            self._connection.row_factory = sqlite3.Row
            self._connection.execute("PRAGMA busy_timeout=5000")
            self._connection.execute("PRAGMA foreign_keys=ON")
            self._connection.execute("PRAGMA synchronous=FULL")
            self._connection.execute("PRAGMA secure_delete=ON")
            self._connection.execute("PRAGMA journal_mode=WAL")
            self._migrate()
            if os.name != "nt":
                os.chmod(self.path.parent, 0o700)
                os.chmod(self.path, 0o600)
        except (OSError, sqlite3.Error, HistoryRepositoryError) as exc:
            try:
                self._connection.close()
            except (AttributeError, sqlite3.Error):
                pass
            raise HistoryRepositoryError("پایگاه تاریخچه باز یا آماده‌سازی نشد.") from exc

    def _migrate(self) -> None:
        version = int(self._connection.execute("PRAGMA user_version").fetchone()[0])
        if version > CURRENT_SCHEMA_VERSION:
            raise HistoryRepositoryError("نسخه پایگاه تاریخچه از این برنامه جدیدتر است.")
        if version == 0:
            with self._connection:
                self._connection.execute("""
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
                    )
                """)
                self._connection.execute("CREATE INDEX history_created_at_idx ON history(created_at DESC)")
                self._connection.execute("CREATE INDEX history_file_hash_idx ON history(file_hash)")
                self._connection.execute("PRAGMA user_version=1")
            version = 1
        if version == 1:
            with self._connection:
                self._connection.execute("ALTER TABLE history ADD COLUMN academic_status TEXT NOT NULL DEFAULT 'not_checked'")
                self._connection.execute("ALTER TABLE history ADD COLUMN page_count INTEGER")
                self._connection.execute("ALTER TABLE history ADD COLUMN updated_at TEXT")
                self._connection.execute("CREATE INDEX history_language_idx ON history(language)")
                self._connection.execute("CREATE INDEX history_review_status_idx ON history(review_status)")
                self._connection.execute("PRAGMA user_version=2")
            version = 2
        if version == 2:
            # Older report rows may contain unvalidated segment labels/scores. Apply
            # the new abstention policy before history filters can surface them.
            rows = self._connection.execute("SELECT id,result_json FROM history").fetchall()
            with self._connection:
                for row in rows:
                    try:
                        payload = json.loads(row["result_json"])
                    except (json.JSONDecodeError, TypeError):
                        continue
                    detection = payload.get("detection_result") if isinstance(payload, dict) else None
                    if not isinstance(detection, dict):
                        continue
                    validation = detection.get("validation_status", "unvalidated")
                    detection.setdefault("validation_status", validation)
                    if validation != "validated_for_scope":
                        if detection.get("classification") in {"ai_like", "human_like"}:
                            detection["classification"] = "inconclusive"
                        detection["prediction_status"] = "insufficient_evidence"
                        detection["estimated_ai_probability"] = None
                        detection["raw_score"] = None
                        detection["score_kind"] = "none"
                        for segment in detection.get("segments", []):
                            if not isinstance(segment, dict):
                                continue
                            if segment.get("classification") in {"ai_like", "human_like"}:
                                segment["classification"] = "inconclusive"
                            segment["score"] = None
                            segment["estimated_ai_probability"] = None
                            segment["score_kind"] = "none"
                    detection.setdefault("prediction_status", "insufficient_evidence")
                    payload["schema_version"] = "2.1"
                    status = detection.get("classification", "inconclusive")
                    self._connection.execute(
                        "UPDATE history SET result_json=?, detection_status=? WHERE id=?",
                        (json.dumps(payload, ensure_ascii=False, separators=(",", ":")), status, row["id"]),
                    )
                self._connection.execute("PRAGMA user_version=3")
            version = 3
        if version == 3:
            # A generated analysis ID is an idempotency key. Preserve historical
            # rows while ensuring retried result delivery cannot insert the same
            # analysis twice. The schema change and index are one transaction.
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                columns = {row[1] for row in self._connection.execute("PRAGMA table_info(history)")}
                if "analysis_id" not in columns:
                    self._connection.execute("ALTER TABLE history ADD COLUMN analysis_id TEXT")
                rows = self._connection.execute("SELECT id,result_json FROM history ORDER BY id").fetchall()
                seen: set[str] = set()
                for row in rows:
                    try:
                        payload = json.loads(row["result_json"])
                    except (json.JSONDecodeError, TypeError):
                        continue
                    analysis_id = payload.get("analysis_id") if isinstance(payload, dict) else None
                    if not isinstance(analysis_id, str) or not analysis_id or len(analysis_id) > 128:
                        continue
                    if analysis_id in seen:
                        analysis_id = None
                    else:
                        seen.add(analysis_id)
                    self._connection.execute(
                        "UPDATE history SET analysis_id=? WHERE id=?", (analysis_id, row["id"]),
                    )
                self._connection.execute(
                    "CREATE UNIQUE INDEX history_analysis_id_idx ON history(analysis_id) "
                    "WHERE analysis_id IS NOT NULL AND analysis_id<>''"
                )
                self._connection.execute("PRAGMA user_version=4")
            except Exception:
                self._connection.rollback()
                raise
            else:
                self._connection.commit()

    @staticmethod
    def _filename(result: AnalysisResultV2) -> str:
        # source_name is a basename from the reader; defensively strip either path style.
        return (result.source_name or "متن مقاله").replace("\\", "/").rsplit("/", 1)[-1][:255]

    def add(self, result: AnalysisResultV2, duration_seconds: float | None = None) -> int:
        # Result serialization is intentionally text-free. A 2 MiB bound protects the local DB.
        result.duration_seconds = duration_seconds if duration_seconds is not None else result.duration_seconds
        try:
            # Research records are persisted only when explicitly opted into during analysis.
            result_data = result.to_dict(
                include_text=False,
                include_research=result.detection_result.research_mode_enabled,
            )
            safe_filename = self._filename(result)
            result_data["source_name"] = safe_filename
            detection_data = result_data.get("detection_result")
            if isinstance(detection_data, dict) and detection_data.get("source_name") is not None:
                detection_data["source_name"] = safe_filename
            payload = json.dumps(result_data, ensure_ascii=False, separators=(",", ":"))
        except (TypeError, ValueError) as exc:
            raise HistoryRepositoryError("گزارش قابل ذخیره‌سازی نیست.") from exc
        if len(payload.encode("utf-8")) > 2 * 1024 * 1024:
            raise HistoryRepositoryError("گزارش از سقف حجم مجاز تاریخچه بزرگ‌تر است.")
        created_at = result.timestamps.get("completed_at") or result.detection_result.timestamp
        analysis_id = result.analysis_id if isinstance(result.analysis_id, str) else ""
        if len(analysis_id) > 128:
            raise HistoryRepositoryError("شناسه تحلیل معتبر نیست.")
        params = (
            created_at, self._filename(result), result.file_hash, result.input_format,
            result.detection_result.language, result.detection_result.display_classification,
            result.provenance_evidence.status, result.academic_quality_result.status,
            result.human_review_status, result.duration_seconds, result.page_count, payload,
        )
        with self._lock:
            try:
                if analysis_id:
                    existing = self._connection.execute(
                        "SELECT id,file_hash FROM history WHERE analysis_id=?", (analysis_id,),
                    ).fetchone()
                    if existing is not None:
                        if existing["file_hash"] != result.file_hash:
                            raise HistoryRepositoryError("شناسه تحلیل تکراری به سند دیگری اشاره می‌کند.")
                        return int(existing["id"])
                with self._connection:
                    cursor = self._connection.execute("""
                        INSERT INTO history (
                            created_at,filename,file_hash,input_format,language,detection_status,
                            provenance_status,academic_status,review_status,duration_seconds,page_count,
                            result_json,updated_at,analysis_id
                        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """, (*params, created_at, analysis_id or None))
                    return int(cursor.lastrowid)
            except sqlite3.IntegrityError as exc:
                if analysis_id:
                    existing = self._connection.execute(
                        "SELECT id,file_hash FROM history WHERE analysis_id=?", (analysis_id,),
                    ).fetchone()
                    if existing is not None and existing["file_hash"] == result.file_hash:
                        return int(existing["id"])
                raise HistoryRepositoryError("ذخیره نتیجه تکراری یا نامعتبر است.") from exc
            except HistoryRepositoryError:
                raise
            except sqlite3.Error as exc:
                raise HistoryRepositoryError("ذخیره نتیجه در تاریخچه انجام نشد.") from exc

    @staticmethod
    def _record(row: sqlite3.Row) -> HistoryRecord:
        try:
            result = analysis_result_from_dict(json.loads(row["result_json"]))
        except (json.JSONDecodeError, TypeError, ValueError, KeyError, AttributeError, IndexError, UnicodeError) as exc:
            raise HistoryRepositoryError("یکی از گزارش‌های تاریخچه قابل بازیابی نیست.") from exc
        return HistoryRecord(
            id=int(row["id"]), created_at=row["created_at"], filename=row["filename"],
            file_hash=row["file_hash"], input_format=row["input_format"], language=row["language"],
            detection_status=row["detection_status"], provenance_status=row["provenance_status"],
            academic_status=row["academic_status"], review_status=row["review_status"],
            duration_seconds=row["duration_seconds"], page_count=row["page_count"], result=result,
        )

    def get(self, record_id: int) -> HistoryRecord | None:
        with self._lock:
            row = self._connection.execute("SELECT * FROM history WHERE id=?", (record_id,)).fetchone()
        return self._record(row) if row else None

    def list_records(
        self, *, search: str = "", date_from: str | date | None = None,
        date_to: str | date | None = None, language: str | None = None,
        status: str | None = None, sort_by: str = "created_at", descending: bool = True,
        limit: int = 50, offset: int = 0,
    ) -> list[HistoryRecord]:
        if not 1 <= limit <= MAX_PAGE_SIZE or offset < 0:
            raise ValueError("محدوده صفحه‌بندی تاریخچه نامعتبر است.")
        start, end = _date_value(date_from, "تاریخ شروع"), _date_value(date_to, "تاریخ پایان")
        if start and end and start > end:
            raise ValueError("تاریخ شروع پس از تاریخ پایان است.")
        if status and status not in STATUS_FILTERS:
            raise ValueError("وضعیت انتخاب‌شده معتبر نیست.")
        if len(search) > MAX_SEARCH_LENGTH:
            raise ValueError("عبارت جست‌وجو بیش از حد طولانی است.")
        columns = {"created_at", "filename", "language", "duration_seconds", "file_hash"}
        if sort_by not in columns:
            raise ValueError("مرتب‌سازی انتخاب‌شده معتبر نیست.")
        clauses: list[str] = []
        params: list[Any] = []
        if search:
            escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            clauses.append("(filename LIKE ? ESCAPE '\\' OR file_hash LIKE ? ESCAPE '\\')")
            params.extend((f"%{escaped}%", f"%{escaped}%"))
        if start:
            clauses.append("substr(created_at,1,10)>=?")
            params.append(start)
        if end:
            clauses.append("substr(created_at,1,10)<=?")
            params.append(end)
        if language:
            clauses.append("language=?")
            params.append(language)
        if status:
            column, value = STATUS_FILTERS[status]
            clauses.append(f"{column}=?")
            params.append(value)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        direction = "DESC" if descending else "ASC"
        sql = f"SELECT * FROM history{where} ORDER BY {sort_by} {direction}, id DESC LIMIT ? OFFSET ?"
        with self._lock:
            rows = self._connection.execute(sql, (*params, limit, offset)).fetchall()
        return [self._record(row) for row in rows]

    def count(self, **filters: Any) -> int:
        # Count independently of the current page length while sharing list validation.
        clauses: list[str] = []
        params: list[Any] = []
        search = filters.get("search", "")
        if len(search) > MAX_SEARCH_LENGTH:
            raise ValueError("عبارت جست‌وجو بیش از حد طولانی است.")
        if search:
            escaped = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            clauses.append("(filename LIKE ? ESCAPE '\\' OR file_hash LIKE ? ESCAPE '\\')")
            params.extend((f"%{escaped}%", f"%{escaped}%"))
        start, end = _date_value(filters.get("date_from"), "تاریخ شروع"), _date_value(filters.get("date_to"), "تاریخ پایان")
        if start and end and start > end:
            raise ValueError("تاریخ شروع پس از تاریخ پایان است.")
        if start:
            clauses.append("substr(created_at,1,10)>=?"); params.append(start)
        if end:
            clauses.append("substr(created_at,1,10)<=?"); params.append(end)
        if filters.get("language"):
            clauses.append("language=?"); params.append(filters["language"])
        if filters.get("status"):
            if filters["status"] not in STATUS_FILTERS:
                raise ValueError("وضعیت انتخاب‌شده معتبر نیست.")
            column, value = STATUS_FILTERS[filters["status"]]
            clauses.append(f"{column}=?"); params.append(value)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with self._lock:
            return int(self._connection.execute(f"SELECT COUNT(*) FROM history{where}", params).fetchone()[0])

    def metrics(self) -> dict[str, float | int | None]:
        with self._lock:
            row = self._connection.execute("""
                SELECT COUNT(*) AS total,
                       SUM(CASE WHEN review_status IN ('pending','follow_up') THEN 1 ELSE 0 END) AS review_count,
                       AVG(duration_seconds) AS average_duration
                FROM history
            """).fetchone()
        return {"total": int(row["total"]), "review": int(row["review_count"] or 0),
                "average_duration": row["average_duration"]}

    def update_review(self, record_id: int, status: str, notes: str = "") -> bool:
        if status not in REVIEW_STATES or len(notes) > 2000:
            raise ValueError("وضعیت یا یادداشت بازبینی معتبر نیست.")
        with self._lock:
            try:
                with self._connection:
                    row = self._connection.execute("SELECT result_json FROM history WHERE id=?", (record_id,)).fetchone()
                    if row is None:
                        return False
                    result = json.loads(row["result_json"])
                    result["human_review_status"] = status
                    result["review_notes"] = notes
                    self._connection.execute("""
                        UPDATE history SET review_status=?, result_json=?, updated_at=? WHERE id=?
                    """, (status, json.dumps(result, ensure_ascii=False, separators=(",", ":")), utc_now_iso(), record_id))
                return True
            except (sqlite3.Error, json.JSONDecodeError) as exc:
                raise HistoryRepositoryError("ثبت وضعیت بازبینی انجام نشد.") from exc

    def delete(self, record_ids: list[int]) -> int:
        ids = list(dict.fromkeys(int(value) for value in record_ids))
        if not ids:
            return 0
        with self._lock:
            try:
                with self._connection:
                    cursor = self._connection.executemany("DELETE FROM history WHERE id=?", ((value,) for value in ids))
                removed = cursor.rowcount
                self._checkpoint_wal()
                return removed
            except sqlite3.Error as exc:
                raise HistoryRepositoryError("حذف گزارش‌های انتخاب‌شده انجام نشد.") from exc

    def delete_all(self) -> int:
        with self._lock:
            try:
                with self._connection:
                    count = int(self._connection.execute("SELECT COUNT(*) FROM history").fetchone()[0])
                    self._connection.execute("DELETE FROM history")
                self._checkpoint_wal()
                return count
            except sqlite3.Error as exc:
                raise HistoryRepositoryError("پاک‌کردن تاریخچه انجام نشد.") from exc

    def close(self) -> None:
        with self._lock:
            try:
                self._connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                self._connection.close()
            except sqlite3.Error as exc:
                raise HistoryRepositoryError("بستن پایگاه تاریخچه انجام نشد.") from exc

    def _checkpoint_wal(self) -> None:
        """Truncate committed delete frames when possible; this is not secure erasure."""
        try:
            self._connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except sqlite3.Error:
            # Logical deletion has already committed; a later close retries the checkpoint.
            pass
