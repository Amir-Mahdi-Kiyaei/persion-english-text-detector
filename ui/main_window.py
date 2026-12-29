"""Persian-first desktop workspace for local article analysis."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import monotonic
from typing import TYPE_CHECKING
from uuid import uuid4

from PyQt5.QtCore import QSettings, QThread, QTimer, Qt, QUrl
from PyQt5.QtGui import QDesktopServices, QFont, QKeySequence, QPageSize, QPdfWriter, QTextDocument
from PyQt5.QtPrintSupport import QPrinter, QPrintPreviewDialog
from PyQt5.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QShortcut,
    QStackedWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.analysis_agent import AnalysisAgent
from src.application import AnalysisOptions, AnalysisService
from src.diagnostics import collect_system_diagnostics, save_system_diagnostics
from src.inference import ModelUnavailable, legacy_model_paths, load_model, model_paths
from src.history_repository import HistoryRecord, HistoryRepository, HistoryRepositoryError
from src.language_detector import detect_language
from src.paths import release_directory, user_data_path
from src.report import save_json, save_segments_csv, save_txt
from src.release_info import DISPLAY_NAME, RELEASE_CHANNEL, RELEASE_VERSION
from src.result_v2 import PIPELINE_VERSION, AnalysisResultV2
from src.utils import count_words, load_settings

from .components import AppSidebar, AppTopbar, ThemeManager, bidi, label, set_text_direction, set_tone
from .pages import ActivityPage, HistoryPage, InspectorPage, MethodPage, ModelsPage, OverviewPage, ReportPage, SettingsPage, WorkspacePage
from .workers import BatchUpdate, BatchWorker, OperationWorker, TrainingWorker

if TYPE_CHECKING:
    from src.document_reader import DocumentReadResult


PAGES = (
    ("overview", "نمای کلی"), ("workspace", "تحلیل جدید"), ("activity", "پردازش"),
    ("report", "گزارش تحلیل"), ("inspector", "بازرس سند"), ("history", "تاریخچه"),
    ("models", "مدل‌ها و سلامت"), ("settings", "تنظیمات"), ("method", "روش‌شناسی"),
)
LANGUAGES = {"fa": "فارسی", "en": "انگلیسی", "mixed": "ترکیبی", "unknown": "نامشخص"}
QUALITY = {"text_available": "متن قابل بررسی", "partial": "استخراج جزئی", "ocr_only": "متن حاصل از OCR", "no_text": "متن در دسترس نیست"}
DETECTION_STATES = {
    "ai_like": "سبک نزدیک‌تر به نمونه‌های ماشینی", "human_like": "سبک نزدیک‌تر به نمونه‌های انسانی",
    "inconclusive": "نامشخص", "unavailable": "در دسترس نیست",
}
PROVENANCE_STATES = {
    "evidence_found": "شواهد یافت شد", "no_evidence_found": "شواهدی یافت نشد",
    "inconclusive": "نامشخص", "not_checked": "بررسی نشده",
}
ACADEMIC_STATES = {"provisional": "بررسی قاعده‌محور اولیه", "unavailable": "در دسترس نیست", "not_checked": "بررسی نشده"}
PHASES = {
    "extraction": "استخراج و تفکیک متن سند", "preflight": "آماده‌سازی متن", "ocr": "خواندن صفحات تصویری با OCR",
    "provenance": "بررسی شواهد منشأ", "metadata": "خواندن متادیتای محلی", "detection": "بررسی آماری سبک متن",
    "academic_quality": "بررسی کیفیت علمی", "academic": "بررسی کیفیت علمی", "report": "آماده‌سازی گزارش",
}
BATCH_STATES = {"queued": "در انتظار", "running": "در حال پردازش", "complete": "تکمیل شد", "failed": "ناموفق", "cancelled": "لغو شد"}
BATCH_STAGES = {"pending": "در صف", "extracting": "استخراج متن", "analyzing": "تحلیل", "reporting": "ساخت گزارش", "completed": "پایان یافته"}
MAX_BATCH_FILES = 10


@dataclass
class SessionResult:
    result: AnalysisResultV2
    duration: float


@dataclass
class BatchEntry:
    path: str
    state: str = "queued"
    detail: str = ""
    history_id: int | None = None
    stage: str = "pending"
    file_type: str = ""
    file_size: int | None = None
    completed_at: str = ""


def number(value: int | float) -> str:
    raw = f"{value:,}" if isinstance(value, int) else f"{value:,.2f}"
    return raw.translate(str.maketrans("0123456789,.", "۰۱۲۳۴۵۶۷۸۹٬٫"))


def needs_review(result: AnalysisResultV2) -> bool:
    return result.review_required and result.human_review_status != "reviewed"


def table_item(value: object, *, technical: bool = False) -> QTableWidgetItem:
    item = QTableWidgetItem(str(value))
    item.setToolTip(str(value))
    if technical:
        item.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    return item


class MainWindow(QMainWindow):
    def __init__(self, *, preferences: QSettings | None = None, history_path: str | Path | None = None) -> None:
        super().__init__()
        self.settings = load_settings()
        self.preferences = preferences or QSettings("Persian AI Writing Inspector", "Desktop")
        self.agent = AnalysisAgent(self.settings)
        self.analysis_service = AnalysisService(agent=self.agent)
        self.max_mb = int(self.settings.get("max_file_size_mb", 10))
        self.max_bytes = self.max_mb * 1024 * 1024
        self.current_result: AnalysisResultV2 | None = None
        self.input_document: DocumentReadResult | None = None
        self.inspection_document: DocumentReadResult | None = None
        self.inspection_analysis_id: str | None = None
        self.analysis_thread: QThread | None = None
        self.analysis_worker: OperationWorker | None = None
        self.training_thread: QThread | None = None
        self.history: dict[int, SessionResult] = {}
        self.history_repo: HistoryRepository | None = None
        self.history_error = ""
        self.history_total = 0
        self.current_history_id: int | None = None
        self.history_page = 0
        try:
            self.history_repo = HistoryRepository(history_path)
        except HistoryRepositoryError as exc:
            self.history_error = str(exc)
        self.batch: list[BatchEntry] = []
        self.next_history_id = 0
        self.retry_callback = None
        self.close_requested = False
        self.inspect_input = False
        self.current_page = "overview"
        self.setWindowTitle(f"{DISPLAY_NAME} | Persian AI Writing Inspector · {RELEASE_VERSION}")
        self.setMinimumSize(620, 340)
        self.setLayoutDirection(Qt.RightToLeft)
        self._build_ui()
        self.settings_page.tesseract.setText(self.preferences.value("ocr_tesseract_path", "", type=str))
        self.settings_page.pdftoppm.setText(self.preferences.value("ocr_pdftoppm_path", "", type=str))
        self.settings_page.ocr.setChecked(self.preferences.value("ocr_enabled", False, type=bool))
        self.settings_page.release_info.setText(
            f"{DISPLAY_NAME} · نسخهٔ {RELEASE_VERSION} · کانال {RELEASE_CHANNEL} · پردازش محلی"
        )
        available = self.screen().availableGeometry()
        self.resize(min(1280, available.width() - 20), min(760, available.height() - 50))
        self._connect_actions()
        self.splitter_save_timer = QTimer(self)
        self.splitter_save_timer.setSingleShot(True)
        self.splitter_save_timer.setInterval(250)
        self.splitter_save_timer.timeout.connect(self._save_inspector_splitter)
        self.inspector.splitter.splitterMoved.connect(lambda *_: self.splitter_save_timer.start())
        self.inspector.reset_layout.clicked.connect(self._reset_inspector_splitter)
        self._restore_inspector_splitter()
        self.theme = ThemeManager(self)
        self._set_theme(self.preferences.value("theme", "light", type=str))
        font_path = self.preferences.value("ui_font_path", "", type=str)
        if font_path:
            if self.theme.set_font_file(font_path):
                self.settings_page.ui_font_status.setText(
                    f"فونت محلی {self.theme.application_font_family} بارگذاری شد؛ فایل فونت در برنامه کپی یا نصب نشده است."
                )
            else:
                self.settings_page.ui_font_status.setText(
                    "فایل فونت انتخاب‌شده در دسترس نیست؛ فونت نصب‌شده یا فونت سیستم استفاده می‌شود."
                )
        else:
            self._update_ui_font_status()
        self.settings_page.redact.setChecked(self.preferences.value("redact", True, type=bool))
        self.settings_page.research_mode.setChecked(self.preferences.value("research_mode", False, type=bool))
        self._set_report_enabled(False)
        self._refresh_model_status()
        self._update_history()
        self._update_input_stats()
        self._update_actions()
        self._configure_ocr()
        self._refresh_diagnostics()
        self.settings_page.embedded_images.setEnabled(os.environ.get("ARTICLE_C2PA") == "1")
        self.navigate("overview")

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "sidebar") and event.size().width() < 760 and (
            not event.oldSize().isValid() or event.oldSize().width() >= 760
        ) and not self.sidebar.collapsed:
            self.sidebar.toggle()

    def _build_ui(self) -> None:
        shell = QWidget()
        shell.setObjectName("appShell")
        shell.setAttribute(Qt.WA_StyledBackground)
        layout = QHBoxLayout(shell)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.sidebar = AppSidebar(PAGES)
        layout.addWidget(self.sidebar)
        content = QWidget()
        column = QVBoxLayout(content)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        self.topbar = AppTopbar()
        column.addWidget(self.topbar)
        self.stack = QStackedWidget()
        column.addWidget(self.stack, 1)
        layout.addWidget(content, 1)
        self.setCentralWidget(shell)

        self.overview = OverviewPage()
        self.workspace = WorkspacePage(self.max_mb)
        self.activity = ActivityPage()
        self.report = ReportPage()
        self.inspector = InspectorPage()
        self.library = HistoryPage()
        self.models = ModelsPage()
        self.settings_page = SettingsPage()
        self.pages = dict(zip((key for key, _ in PAGES), (
            self.overview, self.workspace, self.activity, self.report, self.inspector,
            self.library, self.models, self.settings_page, MethodPage(),
        )))
        for page in self.pages.values():
            page.content.setObjectName("pageContent")
            self.stack.addWidget(page)
        self.statusBar().addPermanentWidget(label(f"نسخهٔ روش {bidi(PIPELINE_VERSION)}", "muted"))
        self.statusBar().showMessage("آماده برای تحلیل محلی")
        self.stats_timer = QTimer(self)
        self.stats_timer.setSingleShot(True)
        self.stats_timer.setInterval(120)
        self.stats_timer.timeout.connect(self._update_input_stats)

    def _connect_actions(self) -> None:
        self.sidebar.page_changed.connect(self.navigate)
        self.topbar.search.clicked.connect(self._focus_search)
        self.topbar.theme.clicked.connect(self._toggle_theme)
        self.settings_page.theme.currentIndexChanged.connect(self._on_theme_selected)
        self.settings_page.redact.toggled.connect(lambda enabled: self.preferences.setValue("redact", enabled))
        self.workspace.research_mode.toggled.connect(self.settings_page.research_mode.setChecked)
        self.settings_page.research_mode.toggled.connect(self.workspace.research_mode.setChecked)
        self.settings_page.research_mode.toggled.connect(self._on_research_mode_toggled)
        self.settings_page.choose_ui_font.clicked.connect(self._choose_ui_font)
        self.settings_page.reset_ui_font.clicked.connect(self._reset_ui_font)
        self.settings_page.ocr.toggled.connect(self._configure_ocr)
        self.settings_page.pdftoppm.textChanged.connect(self._configure_ocr)
        self.settings_page.tesseract.textChanged.connect(self._configure_ocr)
        self.settings_page.refresh_diagnostics.clicked.connect(self._refresh_diagnostics)
        self.settings_page.export_diagnostics.clicked.connect(self._export_diagnostics)
        self.settings_page.open_user_guide.clicked.connect(self._open_user_guide)
        self.overview.start.clicked.connect(self._new_analysis)
        self.overview.library.clicked.connect(lambda: self.navigate("history"))
        self.overview.recent.itemActivated.connect(lambda item: self._open_record(self.overview.recent, item.row()))
        self.workspace.dropzone.choose_button.clicked.connect(self._load_file)
        self.workspace.dropzone.file_selected.connect(self._start_preflight)
        self.workspace.dropzone.invalid_drop.connect(self._workspace_error)
        self.workspace.paste.clicked.connect(self._paste_text)
        self.workspace.clear.clicked.connect(self._clear_input)
        self.workspace.detach.clicked.connect(self._detach_file)
        self.workspace.editor.textChanged.connect(lambda: self.stats_timer.start())
        self.workspace.editor.textChanged.connect(self._update_actions)
        self.workspace.run.clicked.connect(self._start_analysis)
        self.workspace.batch.clicked.connect(self._choose_batch)
        for option in (self.workspace.provenance, self.workspace.detection, self.workspace.academic):
            option.toggled.connect(self._update_actions)
        self.activity.cancel.clicked.connect(self._cancel_operation)
        self.activity.retry.clicked.connect(self._retry_operation)
        self.activity.back.clicked.connect(lambda: self.navigate("workspace"))
        self.activity.run_batch.clicked.connect(self._start_batch)
        self.activity.queue_table.itemSelectionChanged.connect(self._update_batch_selection)
        self.activity.open_batch_result.clicked.connect(self._open_batch_result)
        self.activity.queue_table.itemActivated.connect(self._open_batch_result)
        self.report.inspect.clicked.connect(lambda: self.navigate("inspector"))
        self.report.export.clicked.connect(self._show_export_menu)
        self.report.review_save.clicked.connect(self._save_review)
        self.report.copy_analysis_id.clicked.connect(
            lambda _checked=False: self._copy_report_value(self.report.copy_analysis_id.property("copy_value"))
        )
        self.report.copy_hash.clicked.connect(
            lambda _checked=False: self._copy_report_value(self.report.copy_hash.property("copy_value"))
        )
        self.report.segments.itemActivated.connect(lambda item: self._jump_report_segment(item.row()))
        self.report.evidence_table.itemActivated.connect(lambda item: self._jump_report_evidence(item.row()))
        self.inspector.page_selector.currentIndexChanged.connect(self._render_inspector_page)
        self.inspector.documents.currentIndexChanged.connect(self._inspector_select_record)
        self.inspector.find.clicked.connect(self._find_in_document)
        self.inspector.search.returnPressed.connect(self._find_in_document)
        self.inspector.zoom_in.clicked.connect(lambda: self.inspector.preview.zoomIn(1))
        self.inspector.zoom_out.clicked.connect(lambda: self.inspector.preview.zoomOut(1))
        self.inspector.sections.itemActivated.connect(self._jump_to_section)
        self.inspector.findings.itemActivated.connect(self._jump_to_finding)
        self.library.search.textChanged.connect(self._history_filter_changed)
        self.library.filter.currentIndexChanged.connect(self._history_filter_changed)
        self.library.language.currentIndexChanged.connect(self._history_filter_changed)
        self.library.sort.currentIndexChanged.connect(self._history_filter_changed)
        self.library.date_from_enabled.toggled.connect(self._history_filter_changed)
        self.library.date_to_enabled.toggled.connect(self._history_filter_changed)
        self.library.date_from.dateChanged.connect(self._history_filter_changed)
        self.library.date_to.dateChanged.connect(self._history_filter_changed)
        self.library.clear.clicked.connect(self._clear_history)
        self.library.delete_selected.clicked.connect(self._delete_selected_history)
        self.library.previous.clicked.connect(lambda: self._change_history_page(-1))
        self.library.next.clicked.connect(lambda: self._change_history_page(1))
        self.library.open.clicked.connect(lambda: self._open_record(self.library.results, self.library.results.currentRow()))
        self.library.results.itemActivated.connect(lambda item: self._open_record(self.library.results, item.row()))
        self.library.results.itemSelectionChanged.connect(self._update_history_selection)
        self.models.refresh.clicked.connect(self._check_model_health)
        self.models.choose_dataset.clicked.connect(self._choose_dataset)
        self.models.train.clicked.connect(self._start_training)
        for key, action in (
            ("Ctrl+O", self._load_file), ("Ctrl+N", self._new_analysis), ("Ctrl+F", self._focus_search),
            ("Ctrl+S", self._show_export_menu), ("Esc", self._cancel_operation),
        ):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(action)

    def _restore_inspector_splitter(self) -> None:
        state = self.preferences.value("inspector_splitter_state")
        try:
            encoded = bytes(state) if state is not None else b""
            if 0 < len(encoded) <= 4096 and self.inspector.splitter.restoreState(encoded):
                return
        except (TypeError, ValueError):
            pass
        self.inspector.splitter.setSizes([1, 3, 1])

    def _save_inspector_splitter(self) -> None:
        self.preferences.setValue("inspector_splitter_state", self.inspector.splitter.saveState())

    def _reset_inspector_splitter(self) -> None:
        self.inspector.splitter.setSizes([1, 3, 1])
        self._save_inspector_splitter()
        self.statusBar().showMessage("اندازه پنل‌های بازرس بازنشانی شد.", 3500)

    def navigate(self, key: str) -> None:
        if key == "inspector" and self.current_page != "inspector":
            self.inspect_input = self.current_page == "workspace" or self.current_result is None
        self.current_page = key
        self.stack.setCurrentWidget(self.pages[key])
        self.sidebar.select(key)
        self.topbar.breadcrumb.setText(f"سنجش مقاله  /  {dict(PAGES)[key]}")
        if key == "inspector":
            self._render_inspector()

    def _focus_search(self) -> None:
        if self.current_page == "inspector":
            field = self.inspector.search
        elif self.current_page == "workspace":
            self.navigate("inspector")
            field = self.inspector.search
        else:
            self.navigate("history")
            field = self.library.search
        field.setFocus(Qt.ShortcutFocusReason)
        field.selectAll()

    def _toggle_theme(self) -> None:
        self._set_theme("light" if self.theme.theme == "dark" else "dark")

    def _on_theme_selected(self) -> None:
        self._set_theme(self.settings_page.theme.currentData())

    def _set_theme(self, value: str) -> None:
        self.theme.apply(value)
        self.topbar.theme.setText("تم روشن" if self.theme.theme == "dark" else "تم تیره")
        selector = self.settings_page.theme
        previous = selector.blockSignals(True)
        selector.setCurrentIndex(selector.findData(self.theme.theme))
        selector.blockSignals(previous)
        self.preferences.setValue("theme", self.theme.theme)
        self._update_history()

    def _update_ui_font_status(self) -> None:
        family = self.theme.preferred_family()
        if family == "Vazirmatn":
            self.settings_page.ui_font_status.setText("فونت پیش‌فرض برنامه وزیرمتن است.")
        elif family and family.lower().startswith("iranyekan"):
            self.settings_page.ui_font_status.setText(
                f"{family} از فونت‌های نصب‌شده انتخاب شد؛ فایل فونت در بسته برنامه قرار ندارد."
            )
        elif family:
            self.settings_page.ui_font_status.setText(
                f"فونت جایگزین سیستم: {family}؛ برای ایران‌یکان از فایل دارای مجوز خود استفاده کنید."
            )
        else:
            self.settings_page.ui_font_status.setText("فونت پیش‌فرض سیستم استفاده می‌شود.")

    def _choose_ui_font(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "انتخاب فایل محلی ایران‌یکان", "", "فونت‌ها (*.ttf *.otf *.ttc)",
        )
        if not path:
            return
        if not self.theme.set_font_file(path):
            QMessageBox.warning(self, "فونت ایران‌یکان", "این فایل یک فونت قابل بارگذاری ایران‌یکان نیست.")
            return
        self.preferences.setValue("ui_font_path", str(Path(path).resolve()))
        self.settings_page.ui_font_status.setText(
            f"{self.theme.application_font_family} فقط برای همین برنامه بارگذاری شد؛ فایل فونت کپی یا نصب نمی‌شود."
        )
        self.statusBar().showMessage("فونت محلی ایران‌یکان بارگذاری شد.", 4000)

    def _reset_ui_font(self) -> None:
        self.theme.set_font_file(None)
        self.preferences.remove("ui_font_path")
        self._update_ui_font_status()

    def _on_research_mode_toggled(self, enabled: bool) -> None:
        self.preferences.setValue("research_mode", enabled)
        if self.current_result is not None:
            self._render_research_panel(self.current_result.detection_result)

    def _configure_ocr(self) -> None:
        paths = self._ocr_paths()
        self.preferences.setValue("ocr_tesseract_path", self.settings_page.tesseract.text().strip())
        self.preferences.setValue("ocr_pdftoppm_path", self.settings_page.pdftoppm.text().strip())
        self.preferences.setValue("ocr_enabled", self.settings_page.ocr.isChecked())
        self.settings_page.ocr.setEnabled(paths is not None)
        if paths and self.settings_page.ocr.isChecked():
            self.settings_page.tool_status.setText("ابزارها هنگام ورود PDF بررسی می‌شوند. متن OCR جداگانه نمایش داده می‌شود.")
        elif paths:
            self.settings_page.tool_status.setText("OCR خاموش است.")
        else:
            self.settings_page.tool_status.setText("OCR در انتظار دو مسیر اجرایی مطلق و محلی است.")

    def _ocr_paths(self) -> tuple[str, str] | None:
        tesseract = self.settings_page.tesseract.text().strip()
        pdftoppm = self.settings_page.pdftoppm.text().strip()
        if all(Path(path).is_absolute() and not path.startswith(("\\\\", "//")) for path in (tesseract, pdftoppm)):
            return tesseract, pdftoppm
        return None

    def _collect_diagnostics(self, *, probe_optional_tools: bool = False) -> dict:
        return collect_system_diagnostics(
            model_dir=self.agent.model_dir,
            tesseract_path=self.settings_page.tesseract.text().strip(),
            pdftoppm_path=self.settings_page.pdftoppm.text().strip(),
            probe_optional_tools=probe_optional_tools,
        )

    def _refresh_diagnostics(self) -> None:
        diagnostics = self._collect_diagnostics()
        self.settings_page.diagnostics.setPlainText(json.dumps(diagnostics, ensure_ascii=False, indent=2))

    def _export_diagnostics(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "ذخیره گزارش عیب‌یابی", "system-diagnostics.json", "گزارش JSON (*.json)"
        )
        if not path:
            return
        try:
            diagnostics = self._collect_diagnostics(probe_optional_tools=True)
            save_system_diagnostics(path, diagnostics)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "ذخیره گزارش ناموفق بود", str(exc))
            return
        self.settings_page.diagnostics.setPlainText(json.dumps(diagnostics, ensure_ascii=False, indent=2))
        self.statusBar().showMessage("گزارش عیب‌یابی بدون محتوای مقاله ذخیره شد.", 5000)

    def _open_user_guide(self) -> None:
        candidates = (
            release_directory() / "Documentation" / "USER_GUIDE_FA.pdf",
            release_directory() / "docs" / "USER_GUIDE_FA.pdf",
        )
        guide = next((path for path in candidates if path.is_file()), None)
        if guide is None:
            QMessageBox.information(self, "راهنمای استفاده", "فایل PDF راهنما در کنار برنامه پیدا نشد.")
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(guide))):
            QMessageBox.warning(self, "بازکردن راهنما", f"بازکردن فایل راهنما ممکن نشد: {guide}")

    def _update_input_stats(self) -> None:
        editor = self.workspace.editor
        text = editor.toPlainText()
        if self.input_document is not None:
            language = self.input_document.language
            words = number(self.input_document.word_count) + " واژه"
        elif len(text) <= 200_000:
            language = detect_language(text)
            words = number(count_words(text)) + " واژه"
        else:
            language = detect_language(text[:200_000])
            words = "شمارش واژه هنگام تحلیل"
        self.workspace.word_count.setText(words)
        self.workspace.char_count.setText(number(len(text)) + " نویسه")
        self.workspace.language.setText("زبان " + LANGUAGES.get(language, language))
        set_text_direction(editor, language)

    def _update_actions(self) -> None:
        free = self.analysis_thread is None and self.training_thread is None
        options = any(box.isChecked() for box in (self.workspace.provenance, self.workspace.detection, self.workspace.academic))
        has_input = self.input_document is not None or not self.workspace.editor.document().isEmpty()
        self.workspace.run.setEnabled(free and options and has_input)
        self.workspace.batch.setEnabled(free and options)
        self.workspace.dropzone.choose_button.setEnabled(free)
        self.workspace.dropzone.setAcceptDrops(free)
        self.workspace.paste.setEnabled(free)
        self.workspace.clear.setEnabled(free and has_input)
        self.workspace.detach.setEnabled(free)
        self.models.train.setEnabled(free)
        self.models.refresh.setEnabled(free)
        self.activity.run_batch.setEnabled(free and options and any(item.state == "queued" for item in self.batch))
        self.library.clear.setEnabled(free and self.history_total > 0)
        self.library.delete_selected.setEnabled(free and bool(self.library.results.selectedItems() or self.library.results.currentRow() >= 0))

    def _new_analysis(self) -> None:
        self.navigate("workspace")
        if self.analysis_thread is None and self.training_thread is None:
            self._clear_input()
            self.workspace.editor.setFocus()

    def _clear_input(self) -> None:
        self._set_input_text("", "ورودی مستقیم")
        self.workspace.feedback.hide()
        self.retry_callback = None
        self.activity.retry.hide()

    def _set_input_text(self, text: str, source: str) -> None:
        self.input_document = None
        self.workspace.editor.setReadOnly(False)
        self.workspace.editor.setPlainText(text)
        self.workspace.detach.hide()
        self.workspace.quality.hide()
        self.workspace.input_status.setText(source)
        self._update_input_stats()
        self._update_actions()

    def _detach_file(self) -> None:
        self._set_input_text(self.workspace.editor.toPlainText(), "متن مستقل")
        self.workspace.editor.setFocus()

    def _paste_text(self) -> None:
        text = QApplication.clipboard().text()
        if len(text.encode("utf-8", errors="replace")) > self.max_bytes:
            self._workspace_error("متن چسبانده‌شده از سقف حجم ورودی بیشتر است.")
            return
        self._set_input_text(text, "متن چسبانده‌شده")
        self.workspace.feedback.hide()
        self.workspace.editor.setFocus()

    def _load_file(self) -> None:
        if self.analysis_thread is not None or self.training_thread is not None:
            self.statusBar().showMessage("پس از پایان پردازش، فایل دیگری انتخاب کنید.", 4500)
            return
        path, _ = QFileDialog.getOpenFileName(self, "انتخاب سند محلی", "", "اسناد (*.txt *.docx *.pdf)")
        if path:
            self._start_preflight(path)

    def _start_preflight(self, path: str) -> None:
        if self.analysis_thread is not None or self.training_thread is not None:
            return
        read = self._document_reader()
        worker = OperationWorker(lambda progress, cancelled: read(path, progress, cancelled), "خواندن سند انجام نشد.")
        self._start_operation(worker, self._preflight_finished, "خواندن سند", lambda: self._start_preflight(path))

    def _document_reader(self):
        paths = self._ocr_paths() if self.settings_page.ocr.isChecked() else None
        inspect_images = self.settings_page.embedded_images.isEnabled() and self.settings_page.embedded_images.isChecked()
        max_bytes = self.max_bytes

        def prepare(path, progress, cancelled):
            from src.document_reader import read_document

            provider = None
            if paths:
                from src.document_ocr import TesseractOcr

                provider = TesseractOcr(*paths)
            progress("extraction")
            return read_document(path, max_bytes, allow_empty=True, ocr_provider=provider, cancelled=cancelled, inspect_images=inspect_images)

        return prepare

    def _preflight_finished(self, document: DocumentReadResult) -> None:
        self.input_document = document
        self.workspace.editor.setReadOnly(True)
        self.workspace.editor.setPlainText(document.cleaned_text or document.ocr_text or "")
        self.workspace.detach.setVisible(bool(document.cleaned_text))
        self.workspace.input_status.setText(f"{bidi(document.source_name)}   ·   {bidi(document.input_type.upper())}")
        details = [QUALITY.get(document.extraction_quality, document.extraction_quality)]
        if document.page_count is not None:
            details.append(number(document.page_count) + " صفحه")
        details.append(number(len(document.sections)) + " بخش")
        if document.scanned:
            details.append("دارای صفحات تصویری")
        self.workspace.quality.setText("  ·  ".join(details) + (("\n" + "\n".join(document.warnings)) if document.warnings else ""))
        set_tone(self.workspace.quality, "warning" if document.warnings else "success")
        self.workspace.quality.show()
        self.workspace.feedback.hide()
        self._update_input_stats()
        self._set_report_enabled(self.current_result is not None)
        self.navigate("workspace")

    def _start_analysis(self) -> None:
        if self.analysis_thread is not None or self.training_thread is not None:
            return
        input_document = self.input_document
        text = self.workspace.editor.toPlainText() if input_document is None else ""
        if input_document is None and not text.strip():
            self._workspace_error("برای شروع تحلیل، متن مقاله را وارد کنید یا یک فایل انتخاب کنید.")
            return
        options = self._analysis_options()
        language = self.workspace.language_combo.currentData()
        max_bytes = self.max_bytes
        service = self.analysis_service

        def analyze(progress, cancelled):
            from src.document_reader import read_text

            started = monotonic()
            if input_document is None:
                progress("preflight")
                document = read_text(text, max_bytes=max_bytes, allow_empty=True, cancelled=cancelled)
            else:
                document = input_document
            result = service.analyze_document(
                document, language_override=language, options=options, progress=progress, cancelled=cancelled,
            )
            return result, document, monotonic() - started

        self.workspace.feedback.hide()
        worker = OperationWorker(analyze, "تحلیل مقاله انجام نشد.")
        self._start_operation(worker, self._analysis_finished, "تحلیل مقاله", self._start_analysis)

    def _analysis_options(self) -> AnalysisOptions:
        return AnalysisOptions(
            provenance=self.workspace.provenance.isChecked(),
            detection=self.workspace.detection.isChecked(),
            academic_quality=self.workspace.academic.isChecked(),
            research_mode=self.settings_page.research_mode.isChecked(),
        )

    def _start_operation(self, worker: OperationWorker, on_success, title: str, retry) -> None:
        self.retry_callback = retry
        self.activity.title.setText(title)
        self.activity.detail.setText("آماده‌سازی پردازش…")
        set_tone(self.activity.title, "")
        self.activity.progress.show()
        self.activity.cancel.setEnabled(True)
        self.activity.cancel.show()
        self.activity.retry.hide()
        self.analysis_thread = thread = QThread(self)
        self.analysis_worker = worker
        self.operation_success = on_success
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._operation_progress)
        worker.finished.connect(self._operation_completed)
        worker.failed.connect(self._operation_failed)
        worker.cancelled.connect(self._operation_cancelled)
        worker.stopped.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(self._operation_stopped)
        thread.finished.connect(thread.deleteLater)
        self.workspace.editor.setEnabled(False)
        self._update_actions()
        self.navigate("activity")
        thread.start()

    def _operation_progress(self, phase: str) -> None:
        if self.activity.cancel.isEnabled():
            self.activity.detail.setText(PHASES.get(phase, "در حال پردازش…"))

    def _operation_completed(self, value) -> None:
        self.retry_callback = None
        self._settle_activity("پردازش تکمیل شد", "نتیجه آمادهٔ مشاهده است.", "success")
        self.operation_success(value)

    def _operation_failed(self, message: str) -> None:
        self._settle_activity("پردازش انجام نشد", message, "error")
        self.activity.retry.show()
        if isinstance(self.analysis_worker, BatchWorker):
            self._settle_batch("failed", message)
        self._workspace_error(message)

    def _operation_cancelled(self) -> None:
        self._settle_activity("پردازش لغو شد", "از ورودی می‌توانید دوباره شروع کنید.", "warning")
        self.activity.retry.show()
        if isinstance(self.analysis_worker, BatchWorker):
            self._settle_batch("cancelled", "پردازش دسته‌ای لغو شد.")

    def _settle_activity(self, title: str, message: str, tone: str) -> None:
        self.activity.title.setText(title)
        self.activity.detail.setText(message)
        set_tone(self.activity.title, tone)
        self.activity.progress.hide()
        self.activity.cancel.hide()
        self.statusBar().showMessage(title, 4500)

    def _cancel_operation(self) -> None:
        if self.analysis_worker is None or self.activity.cancel.isHidden():
            return
        self.analysis_worker.cancel()
        self.activity.cancel.setEnabled(False)
        self.activity.detail.setText("درخواست لغو ثبت شد. مرحله جاری در نقطه امن متوقف می‌شود.")

    def _retry_operation(self) -> None:
        if self.analysis_thread is None and self.training_thread is None and self.retry_callback is not None:
            self.retry_callback()

    def _operation_stopped(self) -> None:
        self.analysis_thread = None
        self.analysis_worker = None
        self.operation_success = None
        self.workspace.editor.setEnabled(True)
        self._update_actions()
        if self.close_requested:
            self.close()

    def _workspace_error(self, message: str) -> None:
        self.workspace.feedback.setText(message)
        set_tone(self.workspace.feedback, "error")
        self.workspace.feedback.show()

    def _analysis_finished(self, value) -> None:
        result, self.inspection_document, duration = value
        for entry in self.history.values():
            if entry.result.analysis_id == self.inspection_analysis_id:
                for segment in entry.result.detection_result.segments:
                    segment.text = ""
        self.inspection_analysis_id = result.analysis_id
        self.current_history_id = self._remember_result(result, duration)
        self._render_report(result)
        self.navigate("report")

    def _remember_result(self, result: AnalysisResultV2, duration: float) -> int:
        key: int
        if self.history_repo is not None:
            try:
                key = self.history_repo.add(result, duration)
                self.history_error = ""
            except HistoryRepositoryError as exc:
                self.history_error = str(exc)
                key = self.next_history_id
                self.next_history_id += 1
        else:
            key = self.next_history_id
            self.next_history_id += 1
        self.history[key] = SessionResult(result, duration)
        self.next_history_id = max(self.next_history_id, key + 1)
        if len(self.history) > 25:
            del self.history[next(iter(self.history))]
        self._update_history()
        return key

    def closeEvent(self, event) -> None:
        if self.training_thread is not None:
            self.statusBar().showMessage("برای بستن برنامه، منتظر پایان آموزش بمانید.", 4500)
            event.ignore()
        elif self.analysis_thread is not None:
            self.close_requested = True
            self._cancel_operation()
            event.ignore()
        else:
            self._save_inspector_splitter()
            if self.history_repo is not None:
                try:
                    self.history_repo.close()
                except HistoryRepositoryError:
                    pass
                self.history_repo = None
            super().closeEvent(event)

    def _set_report_enabled(self, enabled: bool) -> None:
        if not enabled:
            self.report.decision.clear()
            self.report.decision_detail.clear()
            self.report.research_panel.hide()
            self.report.research_summary.clear()
            self.report.research_counts.clear()
            self.report.research_detail.clear()
        self.report.export.setEnabled(enabled)
        self.report.inspect.setEnabled(self.input_document is not None or self.inspection_document is not None)
        self.report.review_panel.setVisible(enabled)

    def _render_report(self, result: AnalysisResultV2) -> None:
        self.current_result = result
        for record_id, cached in self.history.items():
            if cached.result.analysis_id == result.analysis_id:
                self.current_history_id = record_id
                break
        report = self.report
        self._set_report_enabled(True)
        report.document.setText(bidi(result.source_name or "متن مقاله"))
        completed = result.timestamps.get("completed_at", "—")
        models = ", ".join(f"{key} {value}" for key, value in result.model_versions.items())
        language = LANGUAGES.get(result.detection_result.language, result.detection_result.language)
        page_count = f"{number(result.page_count)} صفحه" if result.page_count is not None else "تعداد صفحه نامشخص"
        validation = result.detection_result.model_evaluation_summary
        detection = result.detection_result
        decision = detection.model_decision
        if decision:
            title = f"تشخیص مدل · {decision.label}"
            detail = f"{decision.detail}\n{number(decision.words)} واژه از {number(detection.word_count)} واژه امتیاز گرفت."
            if decision.words < 90:
                detail += " متن کوتاه است و خطا محتمل‌تر است."
            detail += " این امتیاز سهم هوش مصنوعی در نگارش متن را نشان نمی‌دهد."
        elif detection.status == "not_checked":
            title, detail = "تشخیص مدل غیرفعال است", "گزینهٔ تشخیص انسانی یا هوش مصنوعی را روشن کنید."
        elif result.extraction_quality != "text_available":
            title, detail = "استخراج متن ناقص است", "متن اصلی را در صفحهٔ تحلیل وارد کنید."
        elif detection.status == "model_unavailable":
            title, detail = "مدل در دسترس نیست", detection.limitations[-2] if len(detection.limitations) > 1 else ""
        elif detection.language == "unknown":
            title, detail = "زبان متن تشخیص داده نشد", "متن فارسی یا انگلیسی وارد کنید."
        elif detection.status == "insufficient":
            title = "متن کافی نیست" if not detection.segments else "امتیازدهی انجام نشد"
            detail = next((s.limitation for s in detection.segments if s.limitation), None) or (
                detection.limitations[-1] if detection.limitations else "حداقل ۳۵ واژه لازم است."
            )
        elif detection.validation_status == "validated_for_scope":
            title, detail = DETECTION_STATES.get(detection.classification, detection.classification), ""
        else:
            title = "این گزارش امتیاز دوکلاسه ندارد"
            detail = next((s.limitation for s in detection.segments if s.limitation), None) or "متن اصلی را در نسخهٔ جدید دوباره تحلیل کنید."
        report.decision.setText(title)
        report.decision_detail.setText(detail)
        report.verticalScrollBar().setValue(0)
        report.tabs.setCurrentIndex(1 if detection.status != "not_checked" else 0)
        validation = validation if isinstance(validation, dict) else {}
        scope = str(validation.get("validation_scope") or "نامشخص")
        approved = (
            detection.validation_status == "validated_for_scope"
            and validation.get("academic_validation_verified") is True
            and scope == "academic_article"
        )
        validation_state = {
            "unvalidated": "اعتبارسنجی ثبت نشده",
            "out_of_scope": "خارج از دامنه مقاله دانشگاهی",
            "validated_for_scope": "اعتبارسنجی در دامنه ثبت‌شده",
        }.get(detection.validation_status, "نامشخص")
        dataset_scope = validation.get("evaluation_dataset_scope") or "نامشخص"
        raw_languages = validation.get("evaluated_languages", [])
        evaluated_languages = (
            ", ".join(str(item) for item in raw_languages) if isinstance(raw_languages, list) else ""
        ) or detection.language
        raw_limitations = validation.get("validation_limitations", [])
        validation_limitations = raw_limitations if isinstance(raw_limitations, list) else []
        validation_parts = [
            validation_state,
            f"مدل {validation.get('model_version') or detection.model_version or 'نامشخص'}",
            f"زبان‌های ارزیابی‌شده: {evaluated_languages}",
            f"دامنه داده: {dataset_scope}",
            f"تاریخ نسخه مدل: {str(validation.get('trained_at') or 'نامشخص')[:10]}",
            f"آستانه استفاده دانشگاهی: {'ثبت‌شده' if approved else 'تأیید نشده'}",
        ]
        validation_parts.extend(validation_limitations)
        report.model_validation.setText("\n".join(str(part) for part in validation_parts if part))
        set_tone(report.model_validation, "success" if approved else "warning")
        self._render_research_panel(detection)
        report.overview.setText(
            f"زبان {language}   ·   {number(result.detection_result.word_count)} واژه   ·   {page_count}\n"
            f"وضعیت پردازش: تکمیل‌شده   ·   تحلیل {bidi(completed)}   ·   استخراج: {QUALITY.get(result.extraction_quality, result.extraction_quality)}"
        )
        report.identity.setText(
            f"شناسه تحلیل: {bidi(result.analysis_id or result.document_id)}\n"
            f"هش سند: {bidi(result.file_hash)}\n"
            f"نسخه روش: {bidi(result.pipeline_version)}   ·   نوع ورودی: {bidi(result.input_format)}"
            + (f"   ·   مدل {bidi(models)}" if models else "")
        )
        report.copy_analysis_id.setProperty("copy_value", result.analysis_id or result.document_id)
        report.copy_hash.setProperty("copy_value", result.file_hash)
        provenance = result.provenance_evidence
        capability_names = {"c2pa": "C2PA", "exiftool": "ابزار فراداده", "metadata": "فراداده"}
        capability_states = {
            "not_checked": "بررسی نشده", "not_supported": "پشتیبانی نمی‌شود", "detected": "یافت شد",
            "not_detected": "یافت نشد", "error": "خطا", "trusted": "معتبر", "untrusted": "نامعتبر",
        }
        provenance_summary = number(len(provenance.evidence)) + " مورد ثبت‌شده" if provenance.evidence else "بدون شاهد قابل اتکا"
        capability_summary = "   ·   ".join(
            f"{capability_names.get(key, key)}: {capability_states.get(value, value)}"
            for key, value in provenance.capabilities.items() if key in {"c2pa", "metadata", "exiftool"}
        )
        if capability_summary:
            provenance_summary += "\n" + capability_summary
        report.provenance.update_evidence(
            PROVENANCE_STATES.get(provenance.status, provenance.status),
            provenance_summary,
            "success" if provenance.status == "evidence_found" else "",
        )
        detection_detail = f"{LANGUAGES.get(detection.language, detection.language)}   ·   {number(detection.word_count)} واژه"
        detection_detail += "\nاین وضعیت، درصد متن تولیدشده با هوش مصنوعی نیست."
        if not approved:
            detection_detail += "\nاعتبارسنجی دانشگاهی انجام نشده است."
        report.detection.update_evidence(
            decision.label if decision else title,
            decision.detail if decision else detail or detection_detail,
            "warning" if not decision and not approved else "",
        )
        academic = result.academic_quality_result
        report.academic.update_evidence(
            ACADEMIC_STATES.get(academic.status, academic.status),
            f"نسخه معیار {bidi(academic.rubric_version)}" if academic.axes else "",
        )

        report.evidence_table.setRowCount(len(provenance.evidence))
        for row, evidence in enumerate(provenance.evidence):
            position = f"صفحه {number(evidence.page)}" if evidence.page is not None else evidence.source_location
            for column, value in enumerate((evidence.type, evidence.tool, position, evidence.verification_state, evidence.interpretation)):
                report.evidence_table.setItem(row, column, table_item(value))
        report.evidence_panel.setVisible(bool(provenance.evidence))
        report.rubric.setRowCount(len(academic.axes))
        for row, axis in enumerate(academic.axes):
            state = "نشانه ساختاری" if axis.state == "observed" else "نیازمند داوری"
            if axis.score is not None:
                state += f"  {bidi(f'{axis.score:g}/{axis.score_range[1]:g}')}"
            for column, value in enumerate((axis.name, state, "  ·  ".join((axis.rationale, *axis.evidence)))):
                report.rubric.setItem(row, column, table_item(value))
        for column in (0, 1):
            report.rubric.resizeColumnToContents(column)
        report.academic_panel.setVisible(bool(academic.axes))
        report.segments.setRowCount(len(detection.segments))
        for row, segment in enumerate(detection.segments):
            score = (
                f"امتیاز آماری کالیبره‌شده {segment.score:.4f}"
                if approved and segment.score is not None and segment.score_kind == "calibrated_probability"
                else "نمایش داده نمی‌شود"
            )
            segment_classification = segment.classification
            if not approved and segment_classification in {"ai_like", "human_like"}:
                segment_classification = "inconclusive"
            label_text = DETECTION_STATES.get(segment_classification, segment_classification)
            if segment.model_decision:
                label_text = segment.model_decision.label
                score = number(segment.model_decision.score * 100) + "٪"
            values = (
                number(segment.segment_id), LANGUAGES.get(segment.language, segment.language), number(segment.word_count),
                label_text, score, segment.limitation or "",
            )
            for column, value in enumerate(values):
                report.segments.setItem(row, column, table_item(value, technical=column == 4))
        report.details_summary.setText("قطعه‌ها فقط نشانه‌های آماری هستند. هیچ امتیازی سهم متن تولیدشده با هوش مصنوعی را نشان نمی‌دهد.")
        report.segments_panel.setVisible(bool(detection.segments))
        report.limitations.clear()
        report.limitations.addItems(list(dict.fromkeys(result.limitations + provenance.limitations + academic.limitations + detection.limitations)))
        report.review_status.setCurrentIndex(max(0, report.review_status.findData(result.human_review_status)))
        report.review_notes.setText(result.review_notes)
        self.models.capabilities.setText(
            "قابلیت‌های آخرین تحلیل\n" + "   ·   ".join(bidi(f"{name}: {state}") for name, state in provenance.capabilities.items())
            if provenance.capabilities else "در آخرین تحلیل قابلیت ابزار منشأ ثبت نشد."
        )

    def _render_research_panel(self, detection) -> None:
        from src.research_summary import agreement

        panel = self.report.research_panel
        enabled = self.settings_page.research_mode.isChecked() and detection.research_mode_enabled
        panel.setVisible(enabled)
        if not enabled:
            return
        complete = self.current_result is None or self.current_result.extraction_quality == "text_available"
        state, counts = agreement(detection, complete)
        self.report.research_summary.setText({
            "human_like": "الگوی غالب قطعه‌ها به متن انسانی نزدیک‌تر است",
            "ai_like": "الگوی غالب قطعه‌ها به متن تولیدشده با هوش مصنوعی نزدیک‌تر است",
            "conflict": "نامشخص · قطعه‌ها نتیجه‌های متضاد دارند",
            "mixed": "متن چندزبانه است. هر قطعه را جداگانه بررسی کنید.",
            "partial": "نامشخص · متن به‌طور کامل استخراج نشده است",
            "insufficient": "نامشخص · کمتر از ۹۰ واژه امتیاز گرفته است",
            "inconclusive": "نامشخص · شواهد کافی برای یک الگوی غالب وجود ندارد",
        }[state])
        self.report.research_counts.setText(
            f"تعداد واژه‌های قطعه‌ها به تفکیک برآورد مدل  ·  شبیه انسان {number(counts['human_like'])}  ·  "
            f"شبیه هوش مصنوعی {number(counts['ai_like'])}  ·  نامشخص {number(counts['inconclusive'])}"
        )
        details = ["این برآورد آزمایشی منشأ متن را اثبات نمی‌کند و بر نتیجه رسمی اثر ندارد."]
        if detection.research_predictions:
            for prediction in detection.research_predictions:
                details.append(
                    f"قطعه {number(prediction.segment_id)} · "
                    f"{LANGUAGES.get(prediction.language, prediction.language)} · "
                    f"{DETECTION_STATES.get(prediction.classification, prediction.classification)}"
                )
                if prediction.score is not None:
                    details.append(
                        f"امتیاز مدل ({prediction.score_kind}): {bidi(f'{prediction.score:.4f}')}؛ "
                        "این امتیاز درصد نگارش هوش مصنوعی نیست."
                    )
                if prediction.model_name or prediction.model_version:
                    details.append(
                        f"مدل: {bidi(prediction.model_name or 'نامشخص')} · "
                        f"نسخه {bidi(prediction.model_version or 'نامشخص')}"
                    )
                if prediction.thresholds:
                    thresholds = " · ".join(
                        f"{key}={value:.4f}" for key, value in sorted(prediction.thresholds.items())
                    )
                    details.append(f"آستانه‌ها: {bidi(thresholds)}")
                details.append(
                    f"دامنه اعتبارسنجی: {prediction.validation_scope} · "
                    f"اعتبارسنجی دانشگاهی: {'تأیید شده' if prediction.academic_validation_verified else 'ثبت نشده'}"
                )
                if prediction.abstention_reason:
                    details.append(f"علت امتناع مدل: {prediction.abstention_reason}")
                if prediction.scope_warning:
                    details.append(f"محدودیت تفسیر: {prediction.scope_warning}")
        else:
            details.append("مدل امتیاز قابل ارائه نداد.")
            if detection.research_reason:
                details.append(f"علت: {detection.research_reason}")
        if self.current_result and self.current_result.extraction_quality != "text_available":
            details.append("استخراج ناقص است. متن OCR وارد مدل نشده است.")
        self.report.research_detail.setText("\n".join(details))

    def _inspector_context(self) -> tuple[DocumentReadResult | None, AnalysisResultV2 | None]:
        if self.inspect_input:
            return self.input_document, None
        result = self.current_result
        if result is not None and result.analysis_id == self.inspection_analysis_id:
            return self.inspection_document, result
        if result is not None:
            return None, result
        return self.input_document, None

    def _render_inspector(self) -> None:
        document, result = self._inspector_context()
        view = self.inspector
        previous_documents = view.documents.blockSignals(True)
        view.documents.clear()
        view.documents.addItem("انتخاب گزارش محلی", None)
        try:
            records = self.history_repo.list_records(limit=50, sort_by="created_at") if self.history_repo is not None else self._session_records({"sort_by": "created_at"})[:50]
        except HistoryRepositoryError:
            records = self._session_records({"sort_by": "created_at"})[:50]
        for record in records:
            view.documents.addItem(record.filename or "متن مقاله", record.id)
            view.documents.setItemData(view.documents.count() - 1, record.filename, Qt.ToolTipRole)
        if self.current_history_id is not None:
            selected = view.documents.findData(self.current_history_id)
            if selected >= 0:
                view.documents.setCurrentIndex(selected)
        view.documents.blockSignals(previous_documents)
        previous = view.page_selector.blockSignals(True)
        view.page_selector.clear()
        view.page_selector.addItem("متن کامل", None)
        view.sections.clear()
        view.findings.clear()
        view.limitations.clear()
        view.status.hide()
        if result is not None:
            view.provenance.update_evidence(PROVENANCE_STATES.get(result.provenance_evidence.status, result.provenance_evidence.status))
            detection = result.detection_result
            view.detection.update_evidence(detection.model_decision.label if detection.model_decision else DETECTION_STATES.get(detection.classification, detection.classification))
            view.academic.update_evidence(ACADEMIC_STATES.get(result.academic_quality_result.status, result.academic_quality_result.status))
            view.limitations.addItems(list(dict.fromkeys(result.limitations)))
        else:
            for card in (view.provenance, view.detection, view.academic):
                card.update_evidence("در انتظار گزارش")
        if document is not None:
            view.source.setText(f"{bidi(document.source_name or 'متن مقاله')}   ·   {QUALITY.get(document.extraction_quality, document.extraction_quality)}")
            for page in document.pages:
                view.page_selector.addItem(f"صفحه {number(page.number)}", page.number)
            if document.ocr_text:
                view.page_selector.addItem("متن OCR جداگانه", "ocr")
            for index, section in enumerate(document.sections):
                item = QListWidgetItem(section.title or section.location or section.kind)
                item.setData(Qt.UserRole, index)
                view.sections.addItem(item)
        elif result is not None:
            view.source.setText("متن کامل در تاریخچه ذخیره نشده است. برای پیش‌نمایش، فایل اصلی را دوباره انتخاب کنید.")
        elif self.inspect_input and not self.workspace.editor.document().isEmpty():
            view.source.setText("ورودی متنیِ فضای تحلیل")
        else:
            view.source.setText("هنوز سندی برای پیش‌نمایش انتخاب نشده است.")
        view.page_selector.blockSignals(previous)
        if result is not None:
            for index, evidence in enumerate(result.provenance_evidence.evidence):
                item = QListWidgetItem(f"منشأ   ·   {bidi(evidence.source_location)}")
                item.setData(Qt.UserRole, ("evidence", index))
                view.findings.addItem(item)
            for index, segment in enumerate(result.detection_result.segments):
                item = QListWidgetItem(f"سبک آماری   ·   قطعه {number(segment.segment_id)}")
                item.setData(Qt.UserRole, ("segment", index))
                view.findings.addItem(item)
        self._render_inspector_page()

    def _inspector_select_record(self, index: int) -> None:
        if index <= 0:
            return
        self.inspect_input = False
        self._open_record(self.inspector.documents, index)
        if self.current_page != "inspector":
            self.navigate("inspector")

    def _render_inspector_page(self) -> None:
        document, _ = self._inspector_context()
        page_number = self.inspector.page_selector.currentData()
        if document is None:
            draft = self.workspace.editor.toPlainText() if self.inspect_input else ""
            language = detect_language(draft[:200_000])
            self.inspector.preview.show_text(draft, language)
            if not draft:
                self._inspector_message("متن این گزارش ذخیره نشده است؛ فایل اصلی را دوباره باز کنید.")
        elif page_number is None:
            self.inspector.preview.show_text(document.raw_text, document.language)
        elif page_number == "ocr":
            self.inspector.preview.show_text(document.ocr_text or "", "mixed")
        else:
            page = next(page for page in document.pages if page.number == page_number)
            self.inspector.preview.show_text(page.text or page.ocr_text or "", document.language)

    def _inspector_message(self, text: str) -> None:
        self.inspector.status.setText(text)
        self.inspector.status.setVisible(bool(text))

    def _find_in_document(self) -> None:
        query = self.inspector.search.text()
        if query:
            found = self.inspector.preview.find_next(query)
            self._inspector_message("" if found else "عبارت در نمای انتخاب‌شده پیدا نشد.")

    def _jump_to_section(self, item: QListWidgetItem) -> None:
        document, _ = self._inspector_context()
        if document is None:
            return
        section = document.sections[item.data(Qt.UserRole)]
        self.inspector.page_selector.setCurrentIndex(0)
        self.inspector.preview.jump_to(section.start, section.end)
        self._inspector_message(section.location)

    def _jump_to_finding(self, item: QListWidgetItem) -> None:
        kind, index = item.data(Qt.UserRole)
        if kind == "evidence":
            self._jump_report_evidence(index)
        else:
            self._jump_report_segment(index)

    def _jump_report_evidence(self, index: int) -> None:
        document, result = self._inspector_context()
        if result is None:
            return
        evidence = result.provenance_evidence.evidence[index]
        self.navigate("inspector")
        page_index = self.inspector.page_selector.findData(evidence.page) if evidence.page is not None else -1
        if document is not None and page_index >= 0:
            self.inspector.page_selector.setCurrentIndex(page_index)
        self._inspector_message(f"{evidence.source_location}   ·   {evidence.interpretation}")

    def _jump_report_segment(self, index: int) -> None:
        document, result = self._inspector_context()
        if result is None:
            return
        segment = result.detection_result.segments[index]
        self.navigate("inspector")
        if document is None or not segment.text:
            self._inspector_message("برای این قطعه، متن پیش‌نمایش در دسترس نیست.")
            return
        start = document.raw_text.find(segment.text)
        if start >= 0 and document.raw_text.find(segment.text, start + 1) < 0:
            self.inspector.preview.jump_to(start, start + len(segment.text))
            self._inspector_message("این برجسته‌سازی محدوده قطعه آماری را نشان می‌دهد.")
        else:
            self._inspector_message("موقعیت یکتای این قطعه در متن استخراج‌شده پیدا نشد.")

    def _history_filters(self) -> dict[str, object]:
        return {
            "search": self.library.search.text().strip(),
            "date_from": self.library.date_from.date().toString("yyyy-MM-dd") if self.library.date_from_enabled.isChecked() else None,
            "date_to": self.library.date_to.date().toString("yyyy-MM-dd") if self.library.date_to_enabled.isChecked() else None,
            "language": self.library.language.currentData(),
            "status": self.library.filter.currentData(),
            "sort_by": self.library.sort.currentData() or "created_at",
            "descending": True,
        }

    def _history_filter_changed(self, *_args) -> None:
        self.history_page = 0
        self._update_history()

    def _change_history_page(self, amount: int) -> None:
        maximum_page = max(0, (self.history_filtered_count - 1) // self.library.page_size)
        self.history_page = min(max(0, self.history_page + amount), maximum_page)
        self._update_history()

    def _session_records(self, filters: dict[str, object]) -> list[HistoryRecord]:
        search = str(filters.get("search") or "").casefold()
        language = filters.get("language")
        status = filters.get("status")
        start, end = filters.get("date_from"), filters.get("date_to")
        records: list[HistoryRecord] = []
        for key, session in self.history.items():
            result = session.result
            stamp = result.timestamps.get("completed_at", result.detection_result.timestamp)
            day = stamp[:10]
            if search and search not in f"{result.source_name or 'متن مقاله'} {result.document_id}".casefold():
                continue
            if language and result.detection_result.language != language:
                continue
            if (start and day < str(start)) or (end and day > str(end)):
                continue
            if status == "pending_review" and result.human_review_status != "pending":
                continue
            if status in {"reviewed", "follow_up"} and result.human_review_status != status:
                continue
            if status in {"ai_like", "human_like", "inconclusive", "unavailable"} and result.detection_result.display_classification != status:
                continue
            if status in {"evidence_found", "no_evidence_found"} and result.provenance_evidence.status != status:
                continue
            records.append(HistoryRecord(
                id=key, created_at=stamp, filename=result.source_name or "متن مقاله", file_hash=result.file_hash,
                input_format=result.input_format, language=result.detection_result.language,
                detection_status=result.detection_result.display_classification,
                provenance_status=result.provenance_evidence.status,
                academic_status=result.academic_quality_result.status,
                review_status=result.human_review_status, duration_seconds=session.duration,
                page_count=result.page_count, result=result,
            ))
        sort_by = str(filters.get("sort_by") or "created_at")
        records.sort(key=lambda record: getattr(record, sort_by) or "", reverse=True)
        return records

    def _update_history(self) -> None:
        filters = self._history_filters()
        records: list[HistoryRecord]
        recent: list[HistoryRecord]
        try:
            if self.history_repo is not None:
                metrics = self.history_repo.metrics()
                self.history_total = int(metrics["total"])
                self.overview.metrics["total"].value.setText(number(self.history_total))
                self.overview.metrics["review"].value.setText(number(int(metrics["review"] or 0)))
                average = metrics["average_duration"]
                self.overview.metrics["duration"].value.setText(f"{number(average)} ثانیه" if average is not None else "—")
                recent = self.history_repo.list_records(limit=12, sort_by="created_at")
                self.history_filtered_count = self.history_repo.count(**filters)
                records = self.history_repo.list_records(
                    **filters, limit=self.library.page_size, offset=self.history_page * self.library.page_size,
                )
                self.history_error = ""
            else:
                recent = self._session_records({"sort_by": "created_at"})[:12]
                matching = self._session_records(filters)
                self.history_filtered_count = len(matching)
                self.history_total = len(self.history)
                records = matching[self.history_page * self.library.page_size:(self.history_page + 1) * self.library.page_size]
                self.overview.metrics["total"].value.setText(number(self.history_total))
                self.overview.metrics["review"].value.setText(number(sum(needs_review(item.result) for item in self.history.values())))
                durations = [item.duration for item in self.history.values()]
                average = sum(durations) / len(durations) if durations else None
                self.overview.metrics["duration"].value.setText(f"{number(average)} ثانیه" if average is not None else "—")
        except (HistoryRepositoryError, ValueError, KeyError) as exc:
            self.history_error = str(exc)
            if self.history_repo is not None:
                try:
                    metrics = self.history_repo.metrics()
                    self.history_total = int(metrics["total"])
                    self.overview.metrics["review"].value.setText(number(int(metrics["review"] or 0)))
                    average = metrics["average_duration"]
                    self.overview.metrics["duration"].value.setText(f"{number(average)} ثانیه" if average is not None else "—")
                except HistoryRepositoryError:
                    self.history_total = len(self.history)
            else:
                self.history_total = len(self.history)
            recent = self._session_records({"sort_by": "created_at"})[:12]
            matching = self._session_records(filters)
            self.history_filtered_count = len(matching)
            records = matching[self.history_page * self.library.page_size:(self.history_page + 1) * self.library.page_size]
            self.overview.metrics["total"].value.setText(number(self.history_total))
            self.overview.metrics["review"].value.setText(number(sum(needs_review(item.result) for item in self.history.values())))
            durations = [item.duration for item in self.history.values()]
            average = sum(durations) / len(durations) if durations else None
            self.overview.metrics["duration"].value.setText(f"{number(average)} ثانیه" if average is not None else "—")

        self.settings_page.history_storage.setText(
            self.history_error if self.history_error else
            "تاریخچهٔ محلی فعال است؛ SQLite در پوشه داده‌های محلی کاربر ذخیره می‌شود و رمزنگاری نیست. "
            "برچسب و امتیاز مدل ذخیره می‌شود. متن کامل و فایل مقاله ذخیره نمی‌شود. "
            "حذف سابقه، فایل اصلی را حذف نمی‌کند."
        )
        self.overview.chart.update_data((record.duration_seconds for record in recent if record.duration_seconds is not None), self.theme.colors)
        has_records = self.history_total > 0
        self.overview.recent.setVisible(bool(recent))
        self.overview.empty.setVisible(not recent)
        self.overview.empty_icon.setVisible(not recent)
        self.overview.chart_panel.setVisible(bool(self.overview.chart.values))
        self.overview.library.setEnabled(has_records)
        self._fill_history_table(self.overview.recent, recent[:5], show_id=False)
        self._fill_history_table(self.library.results, records, show_id=True)
        self.library.empty.setText("هیچ گزارشی با این فیلتر پیدا نشد." if self.history_filtered_count else "هنوز گزارشی در تاریخچه نیست.")
        self.library.empty.setVisible(not records)
        self.library.results.setVisible(bool(records))
        current_page = self.history_page + 1 if self.history_filtered_count else 0
        maximum_page = (self.history_filtered_count + self.library.page_size - 1) // self.library.page_size
        self.library.page_label.setText(f"صفحه {number(current_page)} از {number(maximum_page)}")
        self.library.previous.setEnabled(self.history_page > 0)
        self.library.next.setEnabled(self.history_page + 1 < maximum_page)
        self.library.clear.setEnabled(has_records and self.analysis_thread is None and self.training_thread is None)
        self._update_history_selection()

    @staticmethod
    def _fill_history_table(table, records: list[HistoryRecord], *, show_id: bool) -> None:
        table.setSortingEnabled(False)
        table.setRowCount(len(records))
        for row, record in enumerate(records):
            result = record.result
            name = table_item(record.filename or "متن مقاله")
            name.setData(Qt.UserRole, record.id)
            table.setItem(row, 0, name)
            if show_id:
                table.setItem(row, 1, table_item(record.input_format.upper()))
                table.setItem(row, 2, table_item(LANGUAGES.get(record.language, record.language)))
            timestamp = table_item(record.created_at, technical=True)
            review_status = "بازبینی شده" if result.human_review_status == "reviewed" else "بدون علامت بازبینی"
            if needs_review(result):
                review_status = "نیازمند بررسی بیشتر" if result.human_review_status == "follow_up" else "نیازمند بازبینی"
            review = table_item(review_status)
            table.setItem(row, 3 if show_id else 1, timestamp)
            table.setItem(row, 4 if show_id else 2, review)
            decision = result.detection_result.model_decision
            table.setItem(row, 5 if show_id else 3, table_item(decision.label if decision else "—"))

    def _update_history_selection(self) -> None:
        selected_rows = {item.row() for item in self.library.results.selectedItems()}
        if not selected_rows and self.library.results.currentRow() >= 0:
            selected_rows.add(self.library.results.currentRow())
        self.library.open.setEnabled(bool(selected_rows))
        self.library.delete_selected.setEnabled(bool(selected_rows) and self.analysis_thread is None and self.training_thread is None)

    def _open_record(self, table, row: int) -> None:
        item = table.item(row, 0)
        if item is None:
            return
        record_id = item.data(Qt.UserRole)
        cached = self.history.get(record_id)
        result = cached.result if cached is not None else None
        if result is None and self.history_repo is not None:
            try:
                persisted = self.history_repo.get(record_id)
                result = persisted.result if persisted is not None else None
            except HistoryRepositoryError as exc:
                self.statusBar().showMessage(str(exc), 5000)
        if result is not None:
            self.current_history_id = record_id
            if self.inspection_analysis_id != result.analysis_id:
                self.inspection_document = None
            self.inspection_analysis_id = result.analysis_id
            self._render_report(result)
            self.navigate("report")

    def _delete_selected_history(self) -> None:
        rows = {item.row() for item in self.library.results.selectedItems()}
        if not rows and self.library.results.currentRow() >= 0:
            rows.add(self.library.results.currentRow())
        ids = [int(self.library.results.item(row, 0).data(Qt.UserRole)) for row in sorted(rows)]
        if not ids:
            return
        confirmed = QMessageBox.question(
            self, "حذف سابقه‌ها",
            "گزارش‌های انتخاب‌شده از پایگاه محلی حذف می‌شوند. فایل‌های اصلی مقاله دست‌نخورده می‌مانند.",
            QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel,
        )
        if confirmed != QMessageBox.Yes:
            return
        if self.history_repo is not None:
            try:
                self.history_repo.delete(ids)
            except HistoryRepositoryError as exc:
                self.statusBar().showMessage(str(exc), 5000)
                return
        for record_id in ids:
            self.history.pop(record_id, None)
        if self.current_history_id in ids:
            self.current_history_id = None
            self.current_result = None
            self._set_report_enabled(False)
        self._update_history()

    def _clear_history(self) -> None:
        confirmed = QMessageBox.question(
            self, "پاک کردن تاریخچه",
            "همه گزارش‌ها از پایگاه محلی حذف می‌شوند. فایل‌های اصلی مقاله حذف نمی‌شوند.",
            QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel,
        )
        if confirmed != QMessageBox.Yes:
            return
        if self.history_repo is not None:
            try:
                self.history_repo.delete_all()
            except HistoryRepositoryError as exc:
                self.statusBar().showMessage(str(exc), 5000)
                return
        self.history.clear()
        self.current_history_id = None
        self.current_result = None
        self.inspection_document = None
        self.inspection_analysis_id = None
        self._set_report_enabled(False)
        self.report.document.setText("هنوز گزارش موجود نیست")
        self.report.identity.setText("")
        self.report.overview.setText("خلاصه مقاله پس از تحلیل در این بخش نمایش داده می‌شود.")
        for card in (self.report.provenance, self.report.detection, self.report.academic):
            card.update_evidence("در انتظار تحلیل")
        for widget in (self.report.evidence_table, self.report.rubric, self.report.segments):
            widget.setRowCount(0)
        for widget in (self.report.evidence_panel, self.report.academic_panel, self.report.segments_panel):
            widget.hide()
        self.report.limitations.clear()
        self.report.review_notes.clear()
        self.models.capabilities.setText("قابلیت‌های منشأ پس از اجرای تحلیل نمایش داده می‌شود.")
        self._render_inspector()
        self._update_history()
        self.statusBar().showMessage("گزارش‌های ذخیره‌شده پاک شدند؛ فایل‌های اصلی بدون تغییر ماندند.", 4500)

    def _save_review(self) -> None:
        if self.current_result is None:
            return
        status = self.report.review_status.currentData()
        notes = self.report.review_notes.text().strip()
        if self.history_repo is not None and self.current_history_id is not None:
            try:
                self.history_repo.update_review(self.current_history_id, status, notes)
            except (HistoryRepositoryError, ValueError) as exc:
                self.statusBar().showMessage(str(exc), 5000)
                return
        self.current_result.human_review_status = status
        self.current_result.review_notes = notes
        if self.current_history_id in self.history:
            self.history[self.current_history_id] = SessionResult(self.current_result, self.current_result.duration_seconds or 0)
        self._update_history()
        self.statusBar().showMessage("بازبینی در تاریخچهٔ محلی ذخیره شد.", 4500)

    def _copy_report_value(self, value: str | None) -> None:
        if value:
            QApplication.clipboard().setText(str(value))
            self.statusBar().showMessage("مقدار فنی در کلیپ‌بورد کپی شد.", 2500)

    def _show_export_menu(self) -> None:
        if self.current_result is None:
            self.statusBar().showMessage("برای خروجی، ابتدا تحلیل را اجرا کنید.", 4500)
            return
        self.navigate("report")
        menu = QMenu(self)
        for kind, title in (
            ("json", "گزارش JSON"), ("txt", "گزارش TXT"), ("csv", "قطعه‌ها CSV"),
            ("html", "گزارش HTML"), ("pdf", "گزارش PDF"), ("print", "پیش‌نمایش چاپ"),
        ):
            menu.addAction(title, lambda _checked=False, format_name=kind: self._save_report(format_name))
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(self.report.export.mapToGlobal(self.report.export.rect().bottomLeft()))

    def _save_report(self, kind: str) -> None:
        from src.report import save_html

        result = self.current_result
        if result is None:
            return
        redacted = self.settings_page.redact.isChecked()
        if kind == "print":
            document = self._print_document(result, redacted)
            printer = QPrinter(QPrinter.HighResolution)
            preview = QPrintPreviewDialog(printer, self)
            preview.paintRequested.connect(document.print_)
            preview.exec_()
            return
        path, _ = QFileDialog.getSaveFileName(self, "ذخیره گزارش محلی", f"article-analysis.{kind}", f"{kind.upper()} (*.{kind})")
        if not path:
            return
        destination = Path(path)
        try:
            exists = destination.exists() or destination.is_symlink()
        except OSError:
            exists = True
        if exists:
            confirmed = QMessageBox.question(
                self, "جایگزینی گزارش", f"فایل «{destination.name[:120]}» از قبل وجود دارد. جایگزین شود؟",
                QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel,
            )
            if confirmed != QMessageBox.Yes:
                return
        try:
            if kind == "pdf":
                self._write_pdf(result, destination, redacted)
            else:
                exporter = {"json": save_json, "txt": save_txt, "csv": save_segments_csv, "html": save_html}[kind]
                exporter(result, destination, redacted=redacted)
        except (OSError, ValueError):
            QMessageBox.warning(self, "خروجی گزارش", "ذخیره گزارش ممکن نیست. پوشه، دسترسی نوشتن و فضای دیسک را بررسی کنید.")
            return
        self.statusBar().showMessage("گزارش محلی ذخیره شد.", 4500)

    def _print_document(self, result: AnalysisResultV2, redacted: bool) -> QTextDocument:
        from src.report import render_html

        document = QTextDocument()
        options = document.defaultTextOption()
        options.setTextDirection(Qt.RightToLeft)
        document.setDefaultTextOption(options)
        # Keep generated reports independent from the optional proprietary UI font.
        document.setDefaultFont(QFont("Tahoma", 10))
        document.setHtml(render_html(result, redacted=redacted))
        return document

    def _write_pdf(self, result: AnalysisResultV2, path: Path, redacted: bool) -> None:
        with NamedTemporaryFile(suffix=".pdf", dir=path.parent, delete=False) as destination:
            temporary = Path(destination.name)
        local_font_path = self.theme.application_font_path
        try:
            # Qt may embed an application-loaded font in generated PDFs. Remove the
            # optional proprietary font for the synchronous report render, then restore it.
            if local_font_path:
                self.theme.set_font_file(None)
            writer = QPdfWriter(str(temporary))
            writer.setPageSize(QPageSize(QPageSize.A4))
            writer.setResolution(144)
            writer.setTitle("گزارش تحلیل مقاله دانشگاهی")
            self._print_document(result, redacted).print_(writer)
            del writer
            if not temporary.stat().st_size:
                raise OSError("PDF renderer produced no output")
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
            if local_font_path:
                if self.theme.set_font_file(local_font_path):
                    self.settings_page.ui_font_status.setText(
                        f"فونت محلی {self.theme.application_font_family} بارگذاری شد؛ PDF با فونت سیستم ساخته شد."
                    )
                else:
                    self.settings_page.ui_font_status.setText(
                        "فونت محلی دیگر در دسترس نیست؛ فونت سیستم استفاده می‌شود."
                    )

    def _choose_dataset(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "انتخاب دیتاست CSV", "", "CSV (*.csv)")
        if path:
            self.models.dataset_path.setText(path)

    def _choose_batch(self) -> None:
        if self.analysis_thread is not None or self.training_thread is not None:
            return
        paths, _ = QFileDialog.getOpenFileNames(self, "انتخاب دسته‌ای اسناد", "", "اسناد (*.txt *.docx *.pdf)")
        unique: dict[str, str] = {}
        for value in paths:
            path = Path(value)
            unique.setdefault(os.path.normcase(str(path.resolve())), str(path))
        paths = list(unique.values())
        if not paths:
            return
        if len(paths) > MAX_BATCH_FILES:
            self._workspace_error(f"حداکثر {number(MAX_BATCH_FILES)} فایل برای یک دسته مجاز است.")
            return
        self.batch = []
        for path in paths:
            try:
                file_size = Path(path).stat().st_size
            except OSError:
                file_size = None
            self.batch.append(BatchEntry(path, file_type=Path(path).suffix.lstrip(".").upper(), file_size=file_size))
        self.retry_callback = None
        self.activity.retry.hide()
        self._settle_activity("دسته آماده است", "محورهای تحلیل از فضای ورودی اعمال می‌شوند.", "")
        self._update_batch_table()
        self.navigate("activity")

    def _start_batch(self) -> None:
        if self.analysis_thread is not None or self.training_thread is not None:
            return
        records = [(index, entry.path) for index, entry in enumerate(self.batch) if entry.state == "queued"]
        if not records:
            return
        options = self._analysis_options()
        if not (options.provenance or options.detection or options.academic_quality):
            self.activity.detail.setText("از فضای ورودی دست‌کم یک محور تحلیل را انتخاب کنید.")
            return
        language = self.workspace.language_combo.currentData()
        service = self.analysis_service
        read = self._document_reader()

        def analyze_file(path, progress, cancelled):
            document = read(path, progress, cancelled)
            return service.analyze_document(document, language_override=language, options=options, progress=progress, cancelled=cancelled)

        worker = BatchWorker(records, analyze_file)
        worker.item_changed.connect(self._batch_item_changed)
        self._start_operation(worker, self._batch_finished, "پردازش دسته‌ای", self._retry_batch)

    def _batch_item_changed(self, change: BatchUpdate) -> None:
        entry = self.batch[change.index]
        entry.state = change.state
        if change.stage:
            entry.stage = change.stage
        if change.state != "running":
            entry.completed_at = change.completed_at
            if change.state == "complete":
                entry.stage = "completed"
            entry.detail = change.detail
        if change.result is not None:
            entry.file_type = change.result.input_format.upper()
            for segment in change.result.detection_result.segments:
                segment.text = ""
            entry.history_id = self._remember_result(change.result, change.duration)
        self._update_batch_table()

    def _batch_finished(self, _result) -> None:
        completed = sum(entry.state == "complete" for entry in self.batch)
        failed = sum(entry.state == "failed" for entry in self.batch)
        detail = f"تکمیل‌شده {number(completed)}   ·   دارای خطا {number(failed)}"
        self._settle_activity("پردازش دسته‌ای پایان یافت", detail, "warning" if failed else "success")
        if failed:
            self.retry_callback = self._retry_batch
            self.activity.retry.show()

    def _settle_batch(self, state: str, message: str) -> None:
        for entry in self.batch:
            if entry.state in {"queued", "running"}:
                entry.state = state
                entry.detail = message
                if state == "cancelled":
                    entry.stage = "completed"
                entry.completed_at = datetime.now().astimezone().isoformat(timespec="seconds")
        self._update_batch_table()

    def _retry_batch(self) -> None:
        for entry in self.batch:
            if entry.state in {"failed", "cancelled"}:
                entry.state = "queued"
                entry.detail = ""
                entry.stage = "pending"
                entry.completed_at = ""
        self._update_batch_table()
        self._start_batch()

    def _update_batch_table(self) -> None:
        activity = self.activity
        activity.queue.setVisible(bool(self.batch))
        activity.queue_table.setRowCount(len(self.batch))
        for row, entry in enumerate(self.batch):
            size = "نامشخص"
            if entry.file_size is not None:
                size = (f"{number(entry.file_size / (1024 * 1024))} مگابایت" if entry.file_size >= 1024 * 1024
                        else f"{number(max(1, round(entry.file_size / 1024)))} کیلوبایت")
            filename = f"{Path(entry.path).name}   ·   {entry.file_type or '—'}   ·   {size}"
            values = (
                filename, BATCH_STAGES.get(entry.stage, entry.stage), BATCH_STATES[entry.state],
                entry.detail or "—", entry.completed_at or "—",
            )
            for col, value in enumerate(values):
                activity.queue_table.setItem(row, col, table_item(value))
        self.overview.metrics["queue"].value.setText(number(sum(entry.state == "queued" for entry in self.batch)))
        self._update_batch_selection()
        self._update_actions()

    def _update_batch_selection(self) -> None:
        row = self.activity.queue_table.currentRow()
        record = self.batch[row] if 0 <= row < len(self.batch) else None
        self.activity.open_batch_result.setEnabled(record is not None and record.history_id in self.history)

    def _open_batch_result(self, _event=None) -> None:
        row = self.activity.queue_table.currentRow()
        if 0 <= row < len(self.batch):
            record = self.history.get(self.batch[row].history_id)
            if record is not None:
                self._render_report(record.result)
                self.navigate("report")

    def _start_training(self) -> None:
        if self.analysis_thread is not None or self.training_thread is not None:
            return
        path = self.models.dataset_path.text().strip()
        if not path:
            self.models.status.setText("ابتدا یک دیتاست CSV معتبر انتخاب کنید.")
            set_tone(self.models.status, "warning")
            self.models.status.show()
            return
        language = self.models.train_language.currentData()
        candidate_dir = user_data_path("models", "candidates", f"{language}-{uuid4().hex}")
        confirmed = QMessageBox.question(
            self, "تأیید آموزش محلی", "مدل پژوهشی فقط به‌عنوان کاندیدا در پوشه‌ای جدا ذخیره می‌شود؛ مدل فعال تغییر نمی‌کند. ادامه؟",
            QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel,
        )
        if confirmed != QMessageBox.Yes:
            return
        self.training_thread = thread = QThread(self)
        self.training_worker = worker = TrainingWorker(
            language, path, str(candidate_dir), self.models.calibrate.isChecked(),
        )
        self.training_candidate_dir = candidate_dir
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._training_finished)
        worker.failed.connect(self._training_failed)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(self._training_stopped)
        thread.finished.connect(thread.deleteLater)
        self.models.progress.show()
        self.models.status.setText("آموزش محلی در جریان است.")
        set_tone(self.models.status, "")
        self.models.status.show()
        self._update_actions()
        thread.start()

    def _training_finished(self, metadata: dict) -> None:
        digest = metadata.get("artifact_sha256", "ناموجود")
        candidate = getattr(self, "training_candidate_dir", self.agent.model_dir / "candidates")
        self.models.status.setText(
            f"کاندیدا ذخیره شد و فعال نشده است. مسیر: {candidate} · SHA-256: {digest}. "
            "برای استفاده دانشگاهی، اعتبارسنجی مستقل و تأیید جداگانه لازم است."
        )
        set_tone(self.models.status, "warning")
        self._refresh_model_status()

    def _training_failed(self, message: str) -> None:
        self.models.status.setText(message)
        set_tone(self.models.status, "error")

    def _training_stopped(self) -> None:
        self.training_thread = None
        self.training_worker = None
        self.models.progress.hide()
        self._update_actions()

    def _refresh_model_status(self) -> None:
        summaries = []
        for language, widget in (("fa", self.models.fa), ("en", self.models.en)):
            pipeline_path, metadata_path = model_paths(language, self.agent.model_dir)
            if not pipeline_path.is_file() or not metadata_path.is_file():
                pipeline_path, metadata_path = legacy_model_paths(language, self.agent.model_dir)
            title = f"مدل {LANGUAGES[language]}"
            if not pipeline_path.is_file() or not metadata_path.is_file():
                widget.setText(title + "   ·   فایل مدل در دسترس نیست")
                set_tone(widget, "warning")
                continue
            try:
                with metadata_path.open("rb") as handle:
                    raw = handle.read(1024 * 1024 + 1)
                if len(raw) > 1024 * 1024:
                    raise ValueError("metadata size limit")
                root = json.loads(raw)
                metadata = root.get("languages", {}).get(language, root)
                evaluation = metadata.get("evaluation_summary", {}).get("test")
                scope = metadata.get("validation_scope", "general_domain_experimental")
                widget.setText(f"{title}   ·   فایل موجود، سلامت بررسی نشده   ·   {bidi(scope)}")
                if evaluation:
                    summaries.append(f"{language.upper()}\n" + json.dumps(evaluation, ensure_ascii=False, indent=2))
                set_tone(widget, "")
            except (OSError, ValueError, AttributeError):
                widget.setText(title + "   ·   متادیتا خوانده نشد")
                set_tone(widget, "error")
        self.models.metrics.setPlainText("\n\n".join(summaries) if summaries else "معیار ارزیابی ثبت‌شده‌ای در دسترس نیست.")

    def _check_model_health(self) -> None:
        if self.analysis_thread is not None or self.training_thread is not None:
            return
        model_dir = self.agent.model_dir
        trusted = self.agent.settings.get("trusted_model_hashes", {})
        approved = self.agent.settings.get("academic_model_metadata_hashes", {})

        def validate(progress, cancelled):
            from src.operations import check_cancelled

            result = {}
            for language in ("fa", "en"):
                check_cancelled(cancelled)
                try:
                    bundle = load_model(
                        language,
                        model_dir,
                        trusted_sha256=trusted.get(language) if isinstance(trusted, dict) else None,
                        approved_academic_metadata_sha256=approved.get(language) if isinstance(approved, dict) else None,
                    )
                    scope = bundle.metadata.get("validation_scope", "validation_scope: unspecified")
                    result[language] = (True, f"اثر انگشت و بارگذاری بررسی شد   ·   {bidi(scope)}")
                except ModelUnavailable as exc:
                    result[language] = (False, str(exc))
            return result

        worker = OperationWorker(validate, "آزمون سلامت تکمیل نشد.")
        self._start_operation(worker, self._model_health_finished, "آزمون سلامت مدل", self._check_model_health)

    def _model_health_finished(self, results) -> None:
        for language, widget in (("fa", self.models.fa), ("en", self.models.en)):
            checked, message = results[language]
            widget.setText(f"مدل {LANGUAGES[language]}   ·   {message}")
            set_tone(widget, "success" if checked else "warning")
        self.navigate("models")
