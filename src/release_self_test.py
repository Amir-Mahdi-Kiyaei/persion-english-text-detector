"""Bounded packaged-release smoke test; writes only a content-free JSON summary."""

from __future__ import annotations

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Callable

from .diagnostics import collect_system_diagnostics, save_system_diagnostics
from .release_info import BUILD_DATE, RELEASE_CHANNEL, RELEASE_VERSION


def _check(results: dict[str, Any], name: str, operation: Callable[[], Any]) -> Any:
    try:
        value = operation()
    except Exception as exc:
        results[name] = {"status": "failed", "error_type": type(exc).__name__}
        raise
    results[name] = {"status": "passed"}
    return value


def run_release_self_test(output_path: str | Path) -> int:
    """Exercise packaged resources, all input formats, UI, SQLite, and exports."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    if os.name == "nt" and os.environ.get("WINDIR"):
        os.environ.setdefault("QT_QPA_FONTDIR", str(Path(os.environ["WINDIR"]) / "Fonts"))

    results: dict[str, Any] = {}
    report: dict[str, Any] = {
        "schema_version": "1.0", "release_version": RELEASE_VERSION,
        "release_channel": RELEASE_CHANNEL, "build_date": BUILD_DATE,
        "status": "failed", "checks": results,
    }
    try:
        from PyQt5.QtCore import QSettings
        from PyQt5.QtWidgets import QApplication

        from .analysis_agent import AnalysisAgent
        from .application import AnalysisOptions, AnalysisService
        from .diagnostics import save_system_diagnostics
        from .document_reader import read_document
        from .history_repository import HistoryRepository
        from .paths import release_directory
        from .report import save_html, save_json, save_segments_csv, save_txt
        from .result_v2 import AnalysisResultV2
        from ui.main_window import MainWindow

        diagnostics = _check(results, "bundled_models_and_hashes", collect_system_diagnostics)
        if any(value.get("status") != "trusted_hash_match" for value in diagnostics["models"].values()):
            raise RuntimeError("baseline model integrity check failed")

        sample_dir = release_directory() / "Sample-Articles"
        sample_files = (
            sample_dir / "synthetic_persian_article.txt",
            sample_dir / "synthetic_english_article.docx",
            sample_dir / "synthetic_english_article.pdf",
        )
        if not all(path.is_file() for path in sample_files):
            raise FileNotFoundError("synthetic release fixtures are missing")
        agent = AnalysisAgent()
        from .narrative import load_narrative, mechanics
        _check(results, "narrative_model", lambda: load_narrative()["model"].predict_proba(
            [mechanics("او رفت و در را باز کرد. " * 24)]))
        _check(results, "persian_model_load", lambda: agent._load_model("fa"))
        _check(results, "english_model_load", lambda: agent._load_model("en"))
        service = AnalysisService(agent=agent)
        options = AnalysisOptions(provenance=False, detection=True, academic_quality=True, research_mode=True)
        processed: list[tuple[Any, AnalysisResultV2]] = []
        for number, path in enumerate(sample_files, start=1):
            document = _check(results, f"sample_input_{number}", lambda path=path: read_document(path))
            if document.word_count < 90 or document.extraction_quality != "text_available":
                raise RuntimeError("synthetic sample extraction is incomplete")
            result = _check(
                results, f"sample_analysis_{number}",
                lambda document=document: service.analyze_document(document, options=options),
            )
            detection = result.detection_result
            if detection.classification != "inconclusive":
                raise RuntimeError("research escaped the official validation gate")
            if number <= 2:
                lang = "fa" if number == 1 else "en"
                if detection.model_decision is None:
                    raise RuntimeError("missing document decision for " + lang)
                if not any(p.language == lang and p.model_version == "2.0" and p.score_kind == "ensemble_score" and p.score is not None
                           for p in detection.research_predictions):
                    raise RuntimeError("ensemble inference failed for " + lang)
                results["ensemble_" + lang] = {"status": "passed"}
            processed.append((document, result))

        application = QApplication.instance() or QApplication([])
        with TemporaryDirectory(prefix="article-detector-release-selftest-") as temporary:
            root = Path(temporary)
            preferences = QSettings(str(root / "settings.ini"), QSettings.IniFormat)
            window = _check(
                results, "pyqt5_workspace_startup",
                lambda: MainWindow(preferences=preferences, history_path=root / "history.sqlite3"),
            )
            try:
                window.show()
                application.processEvents()
                if len(window.pages) != 9 or window.settings_page.diagnostics.toPlainText() == "":
                    raise RuntimeError("workspace did not initialize all pages and diagnostics")

                document, result = processed[0]
                for sample, example in processed[:2]:
                    plain = service.analyze_document(sample, options=AnalysisOptions(provenance=False, academic_quality=False))
                    window._render_report(plain)
                    decision = plain.detection_result.model_decision
                    if (decision is None or decision != example.detection_result.model_decision
                            or decision.label not in window.report.decision.text()
                            or "٪" not in window.report.decision_detail.text()):
                        raise RuntimeError("missing default threshold decision")
                    results["default_decision_" + plain.detection_result.language] = {"status": "passed"}
                window.workspace.research_mode.setChecked(True)
                window._render_report(result)
                if "Style Ensemble" not in window.report.research_detail.text() or not window.report.research_summary.text():
                    raise RuntimeError("missing research summary")
                results["research_summary"] = {"status": "passed"}
                history_id = _check(results, "sqlite_history_roundtrip", lambda: window.history_repo.add(result))
                record = window.history_repo.get(history_id)
                if record is None or record.file_hash != document.file_hash:
                    raise RuntimeError("SQLite history roundtrip failed")
                if record.result.detection_result.model_decision != result.detection_result.model_decision:
                    raise RuntimeError("SQLite dropped the model decision")

                outputs = {
                    "json": root / "report.json", "txt": root / "report.txt",
                    "csv": root / "segments.csv", "html": root / "report.html",
                    "pdf": root / "report.pdf",
                }
                _check(results, "json_report_export", lambda: save_json(result, outputs["json"], redacted=True))
                _check(results, "txt_report_export", lambda: save_txt(result, outputs["txt"], redacted=True))
                _check(results, "csv_report_export", lambda: save_segments_csv(result, outputs["csv"], redacted=True))
                _check(results, "html_report_export", lambda: save_html(result, outputs["html"], redacted=True))
                _check(results, "pdf_report_export", lambda: window._write_pdf(result, outputs["pdf"], True))
                if not all(path.is_file() and path.stat().st_size > 0 for path in outputs.values()):
                    raise RuntimeError("one or more report exports are empty")
                if outputs["pdf"].read_bytes()[:5] != b"%PDF-":
                    raise RuntimeError("PDF export signature is invalid")
                if json.loads(outputs["json"].read_text(encoding="utf-8")).get("source_name") is not None:
                    raise RuntimeError("redacted JSON contains a source filename")
                results["report_export_files"] = {"status": "passed", "count": len(outputs)}
                results["report_export_files_count"] = len(outputs)
            finally:
                if window.history_repo is not None:
                    window.history_repo.close()
                    window.history_repo = None
                window.close()
                application.processEvents()

        report["status"] = "passed" if all(item.get("status") == "passed" for item in results.values()
                                             if isinstance(item, dict) and "status" in item) else "failed"
        report["checks"] = results
        save_system_diagnostics(output_path, report)
        return 0 if report["status"] == "passed" else 1
    except Exception as exc:
        report["status"] = "failed"
        report["failure_type"] = type(exc).__name__
        report["checks"] = results
        try:
            save_system_diagnostics(output_path, report)
        except Exception:
            return 2
        return 1
