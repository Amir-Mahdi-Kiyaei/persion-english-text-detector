from __future__ import annotations

import json
import os
from hashlib import sha256
from pathlib import Path
from threading import Event, Lock
from time import monotonic

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.name == "nt" and "WINDIR" in os.environ:
    os.environ.setdefault("QT_QPA_FONTDIR", str(Path(os.environ["WINDIR"]) / "Fonts"))

pytest.importorskip("PyQt5")

from PyQt5.QtCore import QSettings, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QFileDialog, QLabel, QMessageBox

from src.application import AnalysisService
from src.inference import ModelBundle
from src.operations import OperationCancelled
from ui.main_window import MainWindow, PAGES


ARTICLE = (
    "A note on coastal vegetation\n\nAbstract\nCoastal vegetation depends on soil moisture.\n\n"
    "Introduction\nWe examined test plots near the coast.\n\nMethods\nThe plots were surveyed in July.\n\n"
    "Results\nFewer plants were recorded on dry ground.\n\nReferences\nExample citation, 2020."
)


@pytest.fixture(scope="session")
def application():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(application, tmp_path):
    preferences = QSettings(str(tmp_path / "ui.ini"), QSettings.IniFormat)
    shell = MainWindow(preferences=preferences, history_path=tmp_path / "history.sqlite3")
    shell.show()
    application.processEvents()
    yield shell
    shell.close()
    wait_until(lambda: shell.analysis_thread is None)
    application.processEvents()


def wait_until(condition, timeout: float = 5.0) -> None:
    deadline = monotonic() + timeout
    while not condition() and monotonic() < deadline:
        QTest.qWait(10)
    assert condition()


def analyze(window, text: str = ARTICLE):
    window.navigate("workspace")
    window.workspace.editor.setPlainText(text)
    window.workspace.run.click()
    wait_until(lambda: window.analysis_thread is None)
    assert window.current_result is not None, window.activity.detail.text()
    return window.current_result


def test_main_window_smoke_and_navigation(window) -> None:
    assert "Persian AI" in window.windowTitle()
    assert any(
        "نسخهٔ روش" in item.text()
        for item in window.statusBar().findChildren(QLabel)
    )
    assert window.layoutDirection() == Qt.RightToLeft
    assert window.sidebar.geometry().right() > window.stack.geometry().right()
    for destination, _ in PAGES:
        window.sidebar.page_buttons[destination].click()
        assert window.current_page == destination
        assert window.stack.currentWidget() is window.pages[destination]
    assert window.report.export.isEnabled() is False


def test_sidebar_theme_and_focus(window, application) -> None:
    window.sidebar.collapse_button.click()
    assert window.sidebar.width() == 62
    assert window.sidebar.page_buttons["models"].accessibleName()
    window.sidebar.collapse_button.click()
    assert window.sidebar.width() == 208
    window.topbar.theme.click()
    assert window.theme.theme == "dark"
    assert window.settings_page.theme.currentData() == "dark"
    assert "#0C1422" in window.styleSheet()
    window.settings_page.theme.setCurrentIndex(0)
    assert "#F6F8FC" in window.styleSheet()
    window.navigate("overview")
    window.activateWindow()
    application.processEvents()
    QTest.keyClick(window, Qt.Key_F, Qt.ControlModifier)
    assert window.current_page == "history"
    assert window.library.search.hasFocus()


def test_ocr_preferences_restore_from_local_qsettings(window, application, tmp_path) -> None:
    tesseract = str(tmp_path / "tools" / "tesseract.exe")
    rasterizer = str(tmp_path / "tools" / "pdftoppm.exe")
    window.settings_page.tesseract.setText(tesseract)
    window.settings_page.pdftoppm.setText(rasterizer)
    window.settings_page.ocr.setChecked(True)
    window.preferences.sync()

    restored_preferences = QSettings(window.preferences.fileName(), QSettings.IniFormat)
    restored = MainWindow(preferences=restored_preferences, history_path=tmp_path / "restored-history.sqlite3")
    try:
        assert restored.settings_page.tesseract.text() == tesseract
        assert restored.settings_page.pdftoppm.text() == rasterizer
        assert restored.settings_page.ocr.isChecked()
        assert restored.settings_page.ocr.isEnabled()
    finally:
        if restored.history_repo is not None:
            restored.history_repo.close()
            restored.history_repo = None
        restored.close()
        application.processEvents()


def test_compact_window_can_scroll_to_every_navigation_item(window, application) -> None:
    window.resize(650, 355)
    application.processEvents()
    assert window.size().width() == 650
    assert window.sidebar.collapsed
    scrollbar = window.sidebar.scroll.verticalScrollBar()
    assert scrollbar.maximum() > 0
    window.navigate("method")
    assert scrollbar.value() > 0
    assert window.pages["method"].verticalScrollBar().maximum() > 0


def test_text_analysis_updates_dashboard_and_report(window) -> None:
    result = analyze(window)
    assert window.current_page == "report"
    assert window.overview.recent.rowCount() == 1
    assert window.overview.chart.values[0] >= 0
    assert window.report.export.isEnabled()
    assert window.report.academic.value.text()
    assert result.academic_quality_result.axes
    assert "%" not in window.report.detection.detail.text()
    assert "اعتبارسنجی ثبت نشده" in window.report.model_validation.text()
    assert "این نتیجه برای اثبات استفاده از هوش مصنوعی کافی نیست" in window.report.notice.text()


def test_research_mode_is_opt_in_separate_and_reopens_from_history(window, monkeypatch) -> None:
    class RawScorePipeline:
        classes_ = ["human", "ai"]

        def decision_function(self, _texts):
            return [0.8]

    bundle = ModelBundle(
        RawScorePipeline(),
        {
            "language": "en",
            "model_name": "ui-test-model",
            "model_version": "ui-1",
            "score_kind": "raw_score",
            "calibration": {"valid": False},
            "thresholds": {"ai_threshold": 0.0, "uncertainty_margin": 0.1, "human_cutoff": -0.1, "ai_cutoff": 0.1},
            "validation_scope": "general_domain_experimental",
            "academic_validation_verified": False,
        },
    )
    monkeypatch.setattr(window.agent, "_load_model", lambda _language: bundle)
    assert window.settings_page.research_mode.isChecked() is False
    assert window.report.research_panel.isHidden()
    window.settings_page.research_mode.setChecked(True)
    assert window._analysis_options().research_mode is True

    result = analyze(
        window,
        "The experiment recorded local plant growth and compared soil moisture across coastal plots "
        "during summer field observations. " * 14,
    )
    detection = result.detection_result
    assert detection.research_mode_enabled
    assert detection.classification == "inconclusive"
    assert detection.research_predictions[0].classification == "ai_like"
    assert window.report.research_panel.isVisible()
    assert "ui-test-model" in window.report.research_detail.text()
    assert "این امتیاز درصد نگارش هوش مصنوعی نیست" in window.report.research_detail.text()
    assert "research_analysis" not in result.to_dict()

    saved = window.history_repo.get(window.current_history_id)
    assert saved is not None
    assert saved.result.detection_result.research_predictions[0].score == 0.8
    window.settings_page.research_mode.setChecked(False)
    assert window.report.research_panel.isHidden()


def test_ui_font_loader_falls_back_for_missing_file(window, tmp_path) -> None:
    assert window.theme.set_font_file(tmp_path / "missing-font.ttf") is False
    invalid_font = tmp_path / "IRANYekanX.ttf"
    invalid_font.write_bytes(b"not a font")
    assert window.theme.set_font_file(invalid_font) is False
    assert window.theme.set_font_file(None) is True
    assert window.theme.preferred_family()


def test_training_completion_does_not_trust_or_activate_candidate(window):
    previous = dict(window.agent.settings.get("trusted_model_hashes", {}))
    window._training_finished({"language": "en", "artifact_sha256": "f" * 64})
    assert window.agent.settings.get("trusted_model_hashes", {}) == previous
    assert "کاندیدا ذخیره شد و فعال نشده است" in window.models.status.text()


def test_empty_and_unselected_options_cannot_run(window) -> None:
    window.navigate("workspace")
    assert not window.workspace.run.isEnabled()
    window.workspace.editor.setPlainText(ARTICLE)
    assert window.workspace.run.isEnabled()
    for checkbox in (window.workspace.academic, window.workspace.detection, window.workspace.provenance):
        checkbox.setChecked(False)
    assert not window.workspace.run.isEnabled()


def test_file_preflight_and_detach(window, tmp_path) -> None:
    path = tmp_path / "متن مقاله sample.txt"
    path.write_text(ARTICLE, encoding="utf-8")
    window._start_preflight(str(path))
    assert window.current_page == "activity"
    wait_until(lambda: window.analysis_thread is None)
    assert window.current_page == "workspace"
    assert window.workspace.editor.isReadOnly()
    assert "sample.txt" in window.workspace.input_status.text()
    assert "استخراج" in window.workspace.quality.text() or "بخش" in window.workspace.quality.text()
    window.navigate("inspector")
    assert "coastal vegetation" in window.inspector.preview.toPlainText()
    window.navigate("workspace")
    window.workspace.detach.click()
    assert window.input_document is None
    assert not window.workspace.editor.isReadOnly()


def test_failed_preflight_can_retry(window, tmp_path) -> None:
    path = tmp_path / "retriable.txt"
    window._start_preflight(str(path))
    wait_until(lambda: window.analysis_thread is None)
    assert not window.activity.retry.isHidden()
    assert not window.workspace.feedback.isHidden()
    path.write_text(ARTICLE, encoding="utf-8")
    window.activity.retry.click()
    wait_until(lambda: window.analysis_thread is None)
    assert window.input_document is not None
    assert window.current_page == "workspace"


def test_cancel_processing_waits_for_worker_and_does_not_record(window, monkeypatch) -> None:
    started = Event()

    def cancellable(_service, _document, *, language_override, options, progress, cancelled):
        progress("detection")
        started.set()
        stop = Event()
        while not cancelled():
            stop.wait(0.01)
        raise OperationCancelled("test cancelled")

    monkeypatch.setattr(AnalysisService, "analyze_document", cancellable)
    window.navigate("workspace")
    window.workspace.editor.setPlainText(ARTICLE)
    window.workspace.run.click()
    wait_until(started.is_set)
    assert window.activity.progress.isVisible()
    window.activity.cancel.click()
    wait_until(lambda: window.analysis_thread is None)
    assert "لغو" in window.activity.title.text()
    assert not window.activity.retry.isHidden()
    assert not window.history


def test_inspector_find_and_zoom(window) -> None:
    analyze(window)
    window.report.inspect.click()
    assert window.current_page == "inspector"
    preview = window.inspector.preview
    assert "coastal vegetation" in preview.toPlainText()
    window.inspector.search.setText("dry ground")
    window.inspector.find.click()
    assert preview.textCursor().selectedText() == "dry ground"
    before = preview.font().pointSize()
    window.inspector.zoom_in.click()
    assert preview.font().pointSize() > before


def test_history_filter_and_clear(window, monkeypatch) -> None:
    result = analyze(window)
    window.navigate("history")
    assert window.library.results.rowCount() == 1
    window.library.search.setText("not-found-123")
    assert window.library.results.rowCount() == 0
    window.library.search.setText(result.document_id)
    window.library.results.setCurrentCell(0, 0)
    window.library.open.click()
    assert window.current_page == "report"
    window.navigate("history")
    monkeypatch.setattr(QMessageBox, "question", lambda *_args: QMessageBox.Yes)
    window.library.clear.click()
    assert window.current_result is None
    assert not window.report.export.isEnabled()


def test_history_selected_deletion_is_confirmed_and_persistent(window, monkeypatch) -> None:
    analyze(window)
    window.navigate("history")
    assert window.library.results.rowCount() == 1
    window.library.results.setCurrentCell(0, 0)
    assert window.library.delete_selected.isEnabled()
    monkeypatch.setattr(QMessageBox, "question", lambda *_args: QMessageBox.Yes)
    window.library.delete_selected.click()
    assert window.history_total == 0
    assert window.history_repo.count() == 0


def test_history_and_report_reopen_after_window_restart(window, application, tmp_path) -> None:
    result = analyze(window)
    history_path = window.history_repo.path
    assert window.report.technical.isChecked() is False
    window.report.technical.setChecked(True)
    window.report.copy_analysis_id.click()
    assert QApplication.clipboard().text() == result.analysis_id
    assert result.analysis_id not in window.report.overview.text()

    window.close()
    application.processEvents()
    second = MainWindow(
        preferences=QSettings(str(tmp_path / "restart.ini"), QSettings.IniFormat),
        history_path=history_path,
    )
    second.show()
    application.processEvents()
    assert second.history_total == 1
    assert second.library.results.rowCount() == 1
    second.library.results.setCurrentCell(0, 0)
    second.library.open.click()
    assert second.current_result is not None
    assert second.current_result.analysis_id == result.analysis_id
    assert all(not segment.text for segment in second.current_result.detection_result.segments)
    second.navigate("inspector")
    assert second.inspector.preview.toPlainText() == ""
    assert "دوباره انتخاب کنید" in second.inspector.source.text()
    second.close()
    application.processEvents()


def test_export_pdf_and_redacted_json_preserves_review_state(window, tmp_path, monkeypatch) -> None:
    result = analyze(window)
    window.report.review_status.setCurrentIndex(1)
    window.report.review_notes.setText("Private reviewer note")
    window.report.review_save.click()
    assert result.human_review_status == "reviewed"
    assert result.review_notes == "Private reviewer note"
    assert window.overview.metrics["review"].value.text() == "۰"
    window.library.filter.setCurrentIndex(1)
    assert window.library.results.rowCount() == 0

    for kind in ("json", "pdf"):
        target = tmp_path / f"article.{kind}"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_args, selected=target: (str(selected), ""))
        window._save_report(kind)
        if kind == "json":
            payload = json.loads(target.read_text(encoding="utf-8"))
            assert payload["human_review_status"] == "reviewed"
            assert not payload.get("review_notes")
        else:
            assert target.read_bytes().startswith(b"%PDF-")


def test_existing_export_requires_confirmation(window, tmp_path, monkeypatch):
    result = analyze(window)
    target = tmp_path / "existing.json"
    target.write_text("keep this file", encoding="utf-8")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_args: (str(target), ""))
    monkeypatch.setattr(QMessageBox, "question", lambda *_args: QMessageBox.Cancel)
    window._save_report("json")
    assert target.read_text(encoding="utf-8") == "keep this file"
    assert result.analysis_id


def test_report_export_handles_unwritable_destination_without_crashing(window, tmp_path, monkeypatch):
    analyze(window)
    blocker = tmp_path / "not-a-directory"
    blocker.write_text("preserve", encoding="utf-8")
    target = blocker / "report.json"
    messages = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_args: (str(target), ""))
    monkeypatch.setattr(QMessageBox, "question", lambda *_args: QMessageBox.Yes)
    monkeypatch.setattr(QMessageBox, "warning", lambda *_args: messages.append("shown"))
    window._save_report("json")
    assert messages == ["shown"]
    assert blocker.read_text(encoding="utf-8") == "preserve"


def test_inspector_splitter_layout_persists_and_can_be_reset(window, application, tmp_path):
    window.resize(1366, 768)
    application.processEvents()
    window.inspector.splitter.setSizes([180, 560, 220])
    application.processEvents()
    window._save_inspector_splitter()
    assert bytes(window.preferences.value("inspector_splitter_state"))

    second = MainWindow(
        preferences=window.preferences,
        history_path=tmp_path / "second-history.sqlite3",
    )
    assert second.inspector.splitter.saveState() == window.inspector.splitter.saveState()
    second._reset_inspector_splitter()
    assert bytes(window.preferences.value("inspector_splitter_state")) == bytes(
        second.inspector.splitter.saveState()
    )
    second.close()


def test_bounded_batch_reports_partial_failure_and_retries_only_that_file(window, tmp_path, monkeypatch) -> None:
    first = tmp_path / "first.txt"
    second = tmp_path / "second.txt"
    first.write_text(ARTICLE, encoding="utf-8")
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *_args: ([str(first), str(second)], ""))
    window.navigate("workspace")
    window.workspace.batch.click()
    assert window.current_page == "activity"
    assert [entry.state for entry in window.batch] == ["queued", "queued"]
    assert window.overview.metrics["queue"].value.text() == "۲"
    window.activity.run_batch.click()
    wait_until(lambda: window.analysis_thread is None)
    assert [entry.state for entry in window.batch] == ["complete", "failed"]
    assert [entry.file_type for entry in window.batch] == ["TXT", "TXT"]
    assert window.batch[0].file_size == first.stat().st_size
    assert window.batch[0].stage == "completed" and window.batch[0].completed_at
    assert window.batch[1].detail and window.batch[1].completed_at
    assert len(window.history) == 1
    second.write_text(ARTICLE + " Another note.", encoding="utf-8")
    window.activity.retry.click()
    wait_until(lambda: window.analysis_thread is None)
    assert [entry.state for entry in window.batch] == ["complete", "complete"]
    assert all(entry.stage == "completed" and entry.completed_at for entry in window.batch)
    assert len(window.history) == 2
    first_result, second_result = (entry.result for entry in window.history.values())
    assert second_result.ledger_receipt["previous_hash"] == first_result.ledger_receipt["entry_hash"]
    window.activity.queue_table.setCurrentCell(1, 0)
    window.activity.open_batch_result.click()
    assert window.current_result.source_name == "second.txt"


def test_ten_item_queue_is_sequential_and_keeps_document_results_bound(window, tmp_path, monkeypatch):
    paths = []
    for index in range(10):
        path = tmp_path / f"نمونه-صف-{index:02d}.txt"
        path.write_text(ARTICLE + f"\nSynthetic queue marker {index}.\n" + ARTICLE, encoding="utf-8")
        paths.append(path)
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *_args: ([str(path) for path in paths], ""))

    lock = Lock()
    active = maximum_active = 0
    original = AnalysisService.analyze_document

    def track_worker(self, document, *args, **kwargs):
        nonlocal active, maximum_active
        with lock:
            active += 1
            maximum_active = max(maximum_active, active)
        try:
            return original(self, document, *args, **kwargs)
        finally:
            with lock:
                active -= 1

    monkeypatch.setattr(AnalysisService, "analyze_document", track_worker)
    window.navigate("workspace")
    window.workspace.batch.click()
    assert len(window.batch) == 10
    window.activity.run_batch.click()
    wait_until(lambda: window.analysis_thread is None, timeout=20)

    assert [entry.state for entry in window.batch] == ["complete"] * 10
    assert maximum_active == 1
    records = [window.history[entry.history_id].result for entry in window.batch]
    assert len({record.analysis_id for record in records}) == 10
    assert [record.source_name for record in records] == [path.name for path in paths]
    assert [record.file_hash for record in records] == [sha256(path.read_bytes()).hexdigest() for path in paths]
