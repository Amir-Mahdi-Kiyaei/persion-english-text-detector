"""Views for the document analysis workflow and session tools."""

from __future__ import annotations

from PyQt5.QtCore import QDate, Qt
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QProgressBar,
    QScrollArea,
    QDateEdit,
    QSplitter,
    QTableWidget,
    QTabWidget,
    QTextBrowser,
    QWidget,
    QVBoxLayout,
)

from .components import (
    DocumentArt,
    icon,
    DocumentPreview,
    DurationChart,
    EvidenceCard,
    FileDropzone,
    MetricCard,
    Page,
    Panel,
    button,
    checked_option,
    configure_table,
    label,
)


def table(columns: list[str], minimum_height: int = 160) -> QTableWidget:
    widget = QTableWidget(0, len(columns))
    configure_table(widget, columns)
    widget.setMinimumHeight(minimum_height)
    return widget


def field(placeholder: str, *, technical: bool = False) -> QLineEdit:
    entry = QLineEdit()
    entry.setAccessibleName(placeholder)
    entry.setPlaceholderText(placeholder)
    if technical:
        entry.setLayoutDirection(Qt.LeftToRight)
        entry.setAlignment(Qt.AlignLeft)
    return entry


class OverviewPage(Page):
    def __init__(self) -> None:
        super().__init__("سنجش و تحلیل مقاله")
        self.body.removeItem(self.heading)
        banner = Panel()
        banner.setObjectName("welcome")
        row = QHBoxLayout()
        intro = QVBoxLayout()
        intro.addStretch()
        intro.addLayout(self.heading)
        intro.addWidget(label("متن فارسی یا انگلیسی را وارد کنید یا فایل مقاله را انتخاب کنید.", "muted"))
        self.start = button("تحلیل مقاله جدید", "primary")
        self.start.setProperty("symbol", "plus")
        intro.addSpacing(6)
        intro.addWidget(self.start, 0, Qt.AlignLeading)
        intro.addStretch()
        row.addLayout(intro, 1)
        self.art = DocumentArt()
        row.addWidget(self.art)
        banner.layout.addLayout(row)
        self.body.addWidget(banner)
        self.metric_columns = 4
        metrics = self.metric_grid = QGridLayout()
        metrics.setSpacing(10)
        self.metrics = {
            "total": MetricCard("مقالات تحلیل‌شده"),
            "queue": MetricCard("در صف"),
            "review": MetricCard("نیازمند بازبینی"),
            "duration": MetricCard("میانگین زمان تحلیل"),
        }
        for index, card in enumerate(self.metrics.values()):
            symbol = ("article", "activity", "inspector", "history")[index]
            color = ("#6550B3", "#18786B", "#AB622B", "#456EAC")[index]
            card.mark.setPixmap(icon(symbol, color, 21).pixmap(21))
            card.mark.setObjectName(symbol)
            metrics.addWidget(card, 0, index)
            metrics.setColumnStretch(index, 1)
        self.body.addLayout(metrics)
        chart = Panel("زمان تحلیل‌های اخیر (ثانیه)")
        self.chart_panel = chart
        self.chart = DurationChart()
        chart.layout.addWidget(self.chart)
        self.body.addWidget(chart)
        recent = Panel()
        header = QHBoxLayout()
        header.addWidget(label("گزارش‌های اخیر", "panelTitle"), 1)
        self.library = button("مشاهده تاریخچه", "tool")
        header.addWidget(self.library)
        recent.layout.addLayout(header)
        self.empty_icon = label()
        self.empty_icon.setAlignment(Qt.AlignCenter)
        self.empty_icon.setPixmap(icon("report", "#9689CE", 48).pixmap(48))
        recent.layout.addStretch(0)
        recent.layout.addWidget(self.empty_icon)
        self.empty = label("هنوز مقاله‌ای تحلیل نشده است.", "muted")
        self.empty.setAlignment(Qt.AlignCenter)
        recent.layout.addWidget(self.empty)
        recent.layout.addStretch(0)
        self.recent = table(["سند", "زمان ثبت", "وضعیت بازبینی", "تشخیص مدل"], 150)
        self.recent.horizontalHeader().setSectionResizeMode(self.recent.horizontalHeader().Stretch)
        recent.layout.addWidget(self.recent, 1)

        self.body.addWidget(recent, 1)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        width = event.size().width()
        self.art.setVisible(width > 660)
        columns = 2 if width < 800 else 4
        if columns != self.metric_columns:
            self.metric_columns = columns
            for index, card in enumerate(self.metrics.values()):
                self.metric_grid.removeWidget(card)
                self.metric_grid.addWidget(card, index // columns, index % columns)
                self.metric_grid.setColumnStretch(index, int(index < columns))


class WorkspacePage(Page):
    def __init__(self, max_mb: int) -> None:
        super().__init__("تحلیل مقاله جدید")
        self.run = button("شروع تحلیل", "primary")
        self.batch = button("انتخاب دسته‌ای")
        self.batch.setToolTip("انتخاب حداکثر ۱۰ فایل محلی برای اجرای متوالی")
        self.run.setProperty("symbol", "activity")
        self.heading.addWidget(self.batch)
        self.heading.addWidget(self.run)
        self.dropzone = FileDropzone(max_mb)
        self.body.addWidget(self.dropzone)

        source = Panel()
        toolbar = QHBoxLayout()
        toolbar.addWidget(label("متن مقاله", "panelTitle"))
        toolbar.addStretch()
        self.paste = button("چسباندن متن")
        self.clear = button("پاک کردن")
        self.detach = button("ویرایش به‌عنوان متن")
        self.detach.setToolTip("پس از ویرایش، ورودی به‌صورت متن مستقل تحلیل می‌شود.")
        self.detach.hide()
        for control in (self.detach, self.paste, self.clear):
            toolbar.addWidget(control)
        source.layout.addLayout(toolbar)
        self.input_status = label("ورودی مستقیم", "muted")
        source.layout.addWidget(self.input_status)
        self.editor = QPlainTextEdit()
        self.editor.setObjectName("articleEditor")
        self.editor.setMinimumHeight(170)
        self.editor.setAccessibleName("متن مقاله")
        self.editor.setPlaceholderText("متن فارسی یا انگلیسی را اینجا وارد کنید.")
        source.layout.addWidget(self.editor, 1)
        stats = QHBoxLayout()
        self.word_count = label("۰ واژه", "muted")
        self.char_count = label("۰ نویسه", "muted")
        self.language = label("زبان نامشخص", "muted")
        for widget in (self.word_count, self.char_count, self.language):
            stats.addWidget(widget)
        stats.addStretch()
        source.layout.addLayout(stats)
        self.quality = label("", "feedback")
        self.quality.hide()
        source.layout.addWidget(self.quality)
        self.body.addWidget(source, 1)

        config = Panel()
        toolbar = QHBoxLayout()
        toolbar.addWidget(label("محورهای تحلیل", "panelTitle"))
        toolbar.addStretch()
        toolbar.addWidget(label("زبان تحلیل", "muted"))
        self.language_combo = QComboBox()
        self.language_combo.setAccessibleName("زبان تحلیل")
        self.language_combo.addItem("خودکار", "auto")
        self.language_combo.addItem("فارسی", "fa")
        self.language_combo.addItem("English", "en")
        toolbar.addWidget(self.language_combo)
        config.layout.addLayout(toolbar)
        options = QHBoxLayout()
        self.provenance = checked_option("شواهد منشأ")
        self.detection = checked_option("تشخیص انسانی یا هوش مصنوعی")
        self.academic = checked_option("کیفیت علمی")
        for checkbox in (self.provenance, self.detection, self.academic):
            options.addWidget(checkbox)
        options.addStretch()
        config.layout.addLayout(options)
        self.research_mode = QCheckBox("نمایش جزئیات پژوهشی و بررسی توافق قطعه‌ها")
        self.research_mode.setToolTip("تشخیص مدل از ۳۵ واژه فعال است. این گزینه فقط جزئیات بیشتری نشان می‌دهد.")
        self.detection.toggled.connect(self.research_mode.setEnabled)
        config.layout.addWidget(self.research_mode)
        self.body.addWidget(config)
        self.feedback = label("", "feedback")
        self.feedback.hide()
        self.body.addWidget(self.feedback)


class ActivityPage(Page):
    def __init__(self) -> None:
        super().__init__("پردازش")
        status = Panel()
        self.title = label("پردازشی در جریان نیست", "panelTitle")
        self.detail = label("پس از انتخاب سند یا شروع تحلیل، وضعیت اینجا نمایش داده می‌شود.", "muted")
        status.layout.addWidget(self.title)
        status.layout.addWidget(self.detail)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.hide()
        self.progress.setAccessibleName("پردازش در جریان")
        status.layout.addWidget(self.progress)
        actions = QHBoxLayout()
        self.cancel = button("لغو پردازش")
        self.cancel.hide()
        self.retry = button("تلاش دوباره", "primary")
        self.retry.hide()
        self.back = button("بازگشت به ورودی")
        actions.addWidget(self.cancel)
        actions.addWidget(self.retry)
        actions.addWidget(self.back)
        actions.addStretch()
        status.layout.addLayout(actions)
        self.body.addWidget(status)
        self.queue = Panel("صف پردازش دسته‌ای")
        self.queue_table = table(["سند / نوع / حجم", "مرحله", "وضعیت", "جزئیات خطا", "زمان پایان"], 220)
        self.queue.layout.addWidget(self.queue_table)
        row = QHBoxLayout()
        self.run_batch = button("شروع پردازش دسته‌ای", "primary")
        self.open_batch_result = button("باز کردن گزارش")
        row.addWidget(self.run_batch)
        row.addWidget(self.open_batch_result)
        row.addStretch()
        self.queue.layout.addLayout(row)
        self.queue.hide()
        self.body.addWidget(self.queue)
        self.body.addStretch(1)


class ReportPage(Page):
    def __init__(self) -> None:
        super().__init__("گزارش تحلیل")
        self.inspect = button("بازرس سند")
        self.export = button("خروجی گزارش", "primary")
        self.heading.addWidget(self.inspect)
        self.heading.addWidget(self.export)
        summary = Panel()
        self.document = label("هنوز گزارش موجود نیست", "panelTitle")
        self.overview = label("خلاصه مقاله پس از تحلیل در این بخش نمایش داده می‌شود.", "muted")
        self.identity = label("", "muted")  # Retained for compatibility; identifiers are in the disclosure below.
        self.notice = label(
            "این نتیجه برای اثبات استفاده از هوش مصنوعی کافی نیست و به بررسی انسانی نیاز دارد.", "feedback",
        )
        summary.layout.addWidget(self.document)
        self.decision = label("", "decision")
        self.decision_detail = label("", "feedback")
        summary.layout.addWidget(self.decision)
        summary.layout.addWidget(self.decision_detail)
        summary.layout.addWidget(self.overview)
        summary.layout.addWidget(self.notice)
        self.body.addWidget(summary)

        validation_panel = Panel("اعتبارسنجی مدل")
        self.model_validation = label("اطلاعات اعتبارسنجی پس از تحلیل نمایش داده می‌شود.", "muted")
        validation_panel.layout.addWidget(self.model_validation)

        self.research_panel = Panel("تحلیل پژوهشی · توافق قطعه‌ها با معیار سخت‌گیرانه")
        self.research_summary = label("", "panelTitle")
        self.research_panel.layout.addWidget(self.research_summary)
        self.research_counts = label("", "muted")
        self.research_panel.layout.addWidget(self.research_counts)
        self.research_detail = label(
            "این بخش با فعال‌سازی حالت پژوهشی و اجرای دوباره تحلیل نمایش داده می‌شود.", "feedback",
        )
        self.research_detail.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        details = QScrollArea()
        details.setWidgetResizable(True)
        details.setMinimumHeight(155)
        details.setMaximumHeight(220)
        details.setWidget(self.research_detail)
        self.research_panel.layout.addWidget(details)
        self.research_panel.hide()
        self.body.addWidget(self.research_panel)
        self.body.addWidget(validation_panel)

        self.technical = QGroupBox("جزئیات فنی (باز و بسته کنید)")
        self.technical.setCheckable(True)
        self.technical.setChecked(False)
        technical_layout = QVBoxLayout(self.technical)
        self.technical_body = QWidget()
        technical_body_layout = QVBoxLayout(self.technical_body)
        technical_body_layout.setContentsMargins(0, 0, 0, 0)
        self.identity.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        technical_body_layout.addWidget(self.identity)
        technical_actions = QHBoxLayout()
        self.copy_analysis_id = button("کپی شناسه تحلیل")
        self.copy_hash = button("کپی هش سند")
        technical_actions.addWidget(self.copy_analysis_id)
        technical_actions.addWidget(self.copy_hash)
        technical_actions.addStretch(1)
        technical_body_layout.addLayout(technical_actions)
        technical_layout.addWidget(self.technical_body)
        self.technical_body.setVisible(False)
        self.technical.toggled.connect(self.technical_body.setVisible)
        self.body.addWidget(self.technical)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        provenance_tab, detection_tab, academic_tab, review_tab = (QWidget() for _ in range(4))
        self.provenance_layout, self.detection_layout, self.academic_layout, self.review_layout = (
            QVBoxLayout(tab) for tab in (provenance_tab, detection_tab, academic_tab, review_tab)
        )
        for page_layout in (self.provenance_layout, self.detection_layout, self.academic_layout, self.review_layout):
            page_layout.setContentsMargins(6, 8, 6, 8)
            page_layout.setSpacing(10)
        self.tabs.addTab(provenance_tab, "منشأ فایل")
        self.tabs.addTab(detection_tab, "تحلیل آماری متن")
        self.tabs.addTab(academic_tab, "ساختار علمی")
        self.tabs.addTab(review_tab, "بازبینی انسانی")
        self.body.addWidget(self.tabs, 1)

        self.provenance = EvidenceCard("شواهد منشأ")
        self.detection = EvidenceCard("سبک آماری متن")
        self.academic = EvidenceCard("کیفیت علمی")
        self.provenance_layout.addWidget(self.provenance)
        self.detection_layout.addWidget(self.detection)
        self.academic_layout.addWidget(self.academic)

        self.evidence_panel = Panel("فهرست شواهد منشأ")
        self.evidence_table = table(["نوع", "ابزار", "موقعیت", "وضعیت", "تفسیر"], 116)
        self.evidence_panel.layout.addWidget(self.evidence_table)
        self.evidence_panel.layout.addWidget(label("فرادادهٔ سازنده به‌تنهایی منشأ نگارش را ثابت نمی‌کند.", "muted"))
        self.provenance_layout.addWidget(self.evidence_panel, 1)
        self.academic_panel = Panel("محورهای بررسی علمی")
        self.rubric = table(["محور", "وضعیت", "توضیح"], 142)
        self.academic_panel.layout.addWidget(self.rubric)
        self.academic_layout.addWidget(self.academic_panel, 1)
        self.segments_panel = Panel("قطعه‌های متن")
        self.details_summary = label("", "muted")
        self.segments = table(["قطعه", "زبان", "واژه", "نتیجه", "امتیاز", "محدودیت"], 160)
        self.segments_panel.layout.addWidget(self.details_summary)
        self.segments_panel.layout.addWidget(self.segments)
        self.detection_layout.addWidget(self.segments_panel, 1)
        limits = Panel("محدودیت‌ها")
        self.limitations = QListWidget()
        self.limitations.setWordWrap(True)
        self.limitations.setMinimumHeight(117)
        limits.layout.addWidget(self.limitations)
        self.review_required = label("پیش از هر تصمیم دانشگاهی، متن اصلی و این گزارش باید توسط انسان بازبینی شوند.", "feedback")
        self.review_layout.addWidget(self.review_required)
        self.review_layout.addWidget(limits, 1)

        self.review_panel = Panel("بازبینی انسانی")
        self.review_status = QComboBox()
        self.review_status.setAccessibleName("وضعیت بازبینی انسانی")
        self.review_status.addItem("در انتظار بازبینی", "pending")
        self.review_status.addItem("بازبینی شده", "reviewed")
        self.review_status.addItem("نیازمند بررسی بیشتر", "follow_up")
        self.review_notes = field("یادداشت بازبین")
        self.review_notes.setMaxLength(2000)
        self.review_save = button("ذخیره بازبینی", "primary")
        actions = QHBoxLayout()
        actions.addWidget(self.review_status)
        actions.addWidget(self.review_notes, 1)
        actions.addWidget(self.review_save)
        self.review_panel.layout.addLayout(actions)
        self.review_layout.addWidget(self.review_panel)


class InspectorPage(Page):
    def __init__(self) -> None:
        super().__init__("بازرس سند", "مرور متن استخراج‌شده و موقعیت شواهد")
        self.source = label("هنوز سندی برای پیش‌نمایش انتخاب نشده است.", "feedback")
        self.body.addWidget(self.source)
        split = QSplitter(Qt.Horizontal)
        split.setObjectName("inspectorSplitter")
        split.setAccessibleName("تقسیم‌کننده پنل‌های بازرس")
        split.setChildrenCollapsible(False)
        documents = Panel("گزارش‌های محلی")
        self.documents = QComboBox()
        self.documents.setAccessibleName("انتخاب گزارش برای بازبینی")
        documents.layout.addWidget(self.documents)
        self.sections = QListWidget()
        self.sections.setAccessibleName("بخش‌های مقاله")
        self.sections.setMinimumHeight(110)
        documents.layout.addWidget(label("بخش‌های مقاله", "muted"))
        documents.layout.addWidget(self.sections, 1)
        split.addWidget(documents)

        preview = Panel("پیش‌نمایش استخراج")
        actions = QHBoxLayout()
        self.page_selector = QComboBox()
        self.page_selector.setAccessibleName("صفحه پیش‌نمایش")
        actions.addWidget(self.page_selector)
        self.search = field("جست‌وجو در متن")
        actions.addWidget(self.search, 1)
        self.find = button("بعدی")
        actions.addWidget(self.find)
        preview.layout.addLayout(actions)
        self.preview = DocumentPreview()
        preview.layout.addWidget(self.preview, 1)
        toolbar = QHBoxLayout()
        self.zoom_in = button("بزرگ‌نمایی +")
        self.zoom_out = button("کوچک‌نمایی −")
        toolbar.addWidget(self.zoom_in)
        toolbar.addWidget(self.zoom_out)
        self.reset_layout = button("بازنشانی چیدمان")
        self.reset_layout.setAccessibleName("بازنشانی اندازه پنل‌های بازرس")
        toolbar.addWidget(self.reset_layout)
        toolbar.addStretch()
        preview.layout.addLayout(toolbar)
        self.status = label("", "muted")
        self.status.hide()
        preview.layout.addWidget(self.status)
        split.addWidget(preview)

        detail = Panel("تحلیل و موارد بازبینی")
        self.provenance = EvidenceCard("شواهد منشأ")
        self.detection = EvidenceCard("سبک آماری متن")
        self.academic = EvidenceCard("ساختار علمی")
        detail.layout.addWidget(self.provenance)
        detail.layout.addWidget(self.detection)
        detail.layout.addWidget(self.academic)
        self.findings = QListWidget()
        self.findings.setAccessibleName("موقعیت شواهد و قطعه‌ها")
        self.findings.setMinimumHeight(110)
        detail.layout.addWidget(label("شواهد و قطعه‌ها", "muted"))
        detail.layout.addWidget(self.findings, 1)
        self.limitations = QListWidget()
        self.limitations.setAccessibleName("محدودیت‌های گزارش")
        self.limitations.setMaximumHeight(100)
        detail.layout.addWidget(label("هشدارها و محدودیت‌ها", "muted"))
        detail.layout.addWidget(self.limitations)
        split.addWidget(detail)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 3)
        split.setStretchFactor(2, 1)
        self.splitter = split
        self.body.addWidget(split, 1)


class HistoryPage(Page):
    def __init__(self) -> None:
        super().__init__("تاریخچه", "گزارش‌ها به‌صورت محلی ذخیره می‌شوند؛ متن مقاله و فایل اصلی در تاریخچه نگه‌داری نمی‌شوند.")
        self.clear = button("پاک کردن همه سابقه‌ها")
        self.heading.addWidget(self.clear)
        panel = Panel()
        controls = QHBoxLayout()
        self.search = field("جست‌وجوی نام یا شناسه سند")
        self.filter = QComboBox()
        self.filter.setAccessibleName("وضعیت بازبینی")
        self.filter.addItem("همه گزارش‌ها", None)
        self.filter.addItem("نیازمند بازبینی", "pending_review")
        self.filter.addItem("بازبینی شده", "reviewed")
        self.filter.addItem("پیگیری بیشتر", "follow_up")
        self.filter.addItem("نتیجه آماری نامشخص", "inconclusive")
        self.filter.addItem("سبک نزدیک به نمونه ماشینی", "ai_like")
        self.filter.addItem("سبک نزدیک به نمونه انسانی", "human_like")
        self.filter.addItem("مدل در دسترس نیست", "unavailable")
        self.filter.addItem("شواهد منشأ یافت شد", "evidence_found")
        self.filter.addItem("شواهد منشأ یافت نشد", "no_evidence_found")
        self.language = QComboBox()
        self.language.setAccessibleName("فیلتر زبان")
        for title, value in (("همه زبان‌ها", None), ("فارسی", "fa"), ("انگلیسی", "en"), ("ترکیبی", "mixed"), ("نامشخص", "unknown")):
            self.language.addItem(title, value)
        controls.addWidget(self.search, 1)
        controls.addWidget(self.language)
        controls.addWidget(self.filter)
        panel.layout.addLayout(controls)
        dates = QHBoxLayout()
        self.date_from_enabled = QCheckBox("از تاریخ")
        self.date_from = QDateEdit(QDate.currentDate())
        self.date_from.setCalendarPopup(True)
        self.date_from.setDisplayFormat("yyyy-MM-dd")
        self.date_from.setEnabled(False)
        self.date_to_enabled = QCheckBox("تا تاریخ")
        self.date_to = QDateEdit(QDate.currentDate())
        self.date_to.setCalendarPopup(True)
        self.date_to.setDisplayFormat("yyyy-MM-dd")
        self.date_to.setEnabled(False)
        self.sort = QComboBox()
        self.sort.setAccessibleName("مرتب‌سازی تاریخچه")
        for title, value in (("جدیدترین", "created_at"), ("نام سند", "filename"), ("زبان", "language"), ("زمان تحلیل", "duration_seconds")):
            self.sort.addItem(title, value)
        dates.addWidget(self.date_from_enabled)
        dates.addWidget(self.date_from)
        dates.addSpacing(8)
        dates.addWidget(self.date_to_enabled)
        dates.addWidget(self.date_to)
        dates.addStretch(1)
        dates.addWidget(label("مرتب‌سازی"))
        dates.addWidget(self.sort)
        panel.layout.addLayout(dates)
        self.empty = label("هنوز گزارشی در تاریخچه نیست.", "muted")
        panel.layout.addWidget(self.empty)
        self.results = table(["نام سند", "نوع", "زبان", "زمان ثبت", "بازبینی", "تشخیص مدل"], 260)
        self.results.setSelectionMode(QTableWidget.ExtendedSelection)
        panel.layout.addWidget(self.results, 1)
        actions = QHBoxLayout()
        self.open = button("باز کردن گزارش", "primary")
        self.delete_selected = button("حذف انتخاب‌شده‌ها")
        self.previous = button("صفحه قبل")
        self.page_label = label("صفحه ۱", "muted", wrap=False)
        self.next = button("صفحه بعد")
        actions.addWidget(self.open)
        actions.addWidget(self.delete_selected)
        actions.addStretch(1)
        actions.addWidget(self.previous)
        actions.addWidget(self.page_label)
        actions.addWidget(self.next)
        panel.layout.addLayout(actions)
        self.body.addWidget(panel, 1)
        self.page_size = 50


class ModelsPage(Page):
    def __init__(self) -> None:
        super().__init__("مدل‌ها و سلامت")
        self.refresh = button("آزمون سلامت محلی")
        self.heading.addWidget(self.refresh)
        health = Panel("مدل‌های محلی")
        self.fa = label("", "feedback")
        self.en = label("", "feedback")
        health.layout.addWidget(self.fa)
        health.layout.addWidget(self.en)
        self.capabilities = label("قابلیت ابزارهای منشأ پس از اجرای تحلیل نمایش داده می‌شود.", "muted")
        health.layout.addWidget(self.capabilities)
        self.body.addWidget(health)

        metrics = Panel("معیارهای ثبت‌شده در متادیتای مدل")
        self.metrics = QTextBrowser()
        self.metrics.setLayoutDirection(Qt.LeftToRight)
        self.metrics.setMinimumHeight(150)
        metrics.layout.addWidget(self.metrics)
        self.body.addWidget(metrics, 1)

        training = Panel(
            "آموزش پژوهشی · خروجی کاندیدا",
            "مدل فعال تغییر نمی‌کند. برای ارزیابی، داده دارای مجوز و منشأ مستند به‌کار ببرید.",
        )
        files = QHBoxLayout()
        self.dataset_path = field("مسیر دیتاست CSV", technical=True)
        self.choose_dataset = button("انتخاب CSV")
        files.addWidget(self.dataset_path, 1)
        files.addWidget(self.choose_dataset)
        training.layout.addLayout(files)
        controls = QHBoxLayout()
        self.train_language = QComboBox()
        self.train_language.setAccessibleName("زبان آموزش")
        self.train_language.addItem("فارسی", "fa")
        self.train_language.addItem("English", "en")
        self.calibrate = QCheckBox("درخواست کالیبراسیون")
        self.train = button("شروع آموزش")
        controls.addWidget(self.train_language)
        controls.addWidget(self.calibrate)
        controls.addWidget(self.train)
        controls.addStretch()
        training.layout.addLayout(controls)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.hide()
        training.layout.addWidget(self.progress)
        self.status = label("", "feedback")
        self.status.hide()
        training.layout.addWidget(self.status)
        self.body.addWidget(training)


class SettingsPage(Page):
    def __init__(self) -> None:
        super().__init__("تنظیمات")
        display = Panel("نمایش و خروجی")
        form = QFormLayout()
        self.theme = QComboBox()
        self.theme.setAccessibleName("تم رابط")
        self.theme.addItem("روشن", "light")
        self.theme.addItem("تیره", "dark")
        form.addRow("تم رابط", self.theme)
        self.redact = checked_option("حذف نام سند و متن قطعه‌ها در خروجی")
        form.addRow("حریم خصوصی خروجی", self.redact)
        self.research_mode = QCheckBox("نمایش جزئیات پژوهشی و بررسی توافق قطعه‌ها")
        self.research_mode.setAccessibleName("فعال‌سازی Research Mode")
        form.addRow("حالت پژوهشی", self.research_mode)
        display.layout.addLayout(form)
        self.research_notice = label(
            "این گزینه به‌صورت پیش‌فرض خاموش است. سیگنال پژوهشی آزمایشی است، نتیجه رسمی را تغییر نمی‌دهد و برای تصمیم دانشگاهی اعتبارسنجی نشده است.",
            "feedback",
        )
        display.layout.addWidget(self.research_notice)
        font_row = QHBoxLayout()
        self.choose_ui_font = button("انتخاب فایل ایران‌یکان")
        self.reset_ui_font = button("فونت پیش‌فرض برنامه")
        font_row.addWidget(self.choose_ui_font)
        font_row.addWidget(self.reset_ui_font)
        font_row.addStretch(1)
        display.layout.addLayout(font_row)
        self.ui_font_status = label("فونت سیستم انتخاب شده است.", "muted")
        display.layout.addWidget(self.ui_font_status)
        self.history_storage = label(
            "تاریخچهٔ محلی فعال است. SQLite معمولی رمزنگاری‌شده نیست؛ متن کامل و فایل مقاله ذخیره نمی‌شود. در تحلیل‌های با حالت پژوهشی، سیگنال مدل نیز در تاریخچه می‌ماند. حذف سابقه، فایل اصلی را حذف نمی‌کند.",
            "feedback",
        )
        display.layout.addWidget(self.history_storage)
        self.body.addWidget(display)

        tools = Panel("استخراج اختیاری OCR", "برای فعال‌سازی OCR فارسی و انگلیسی، مسیر ابزارهای محلی را وارد کنید.")
        form = QFormLayout()
        self.tesseract = field("مسیر اجرایی Tesseract", technical=True)
        self.pdftoppm = field("مسیر اجرایی pdftoppm", technical=True)
        form.addRow("Tesseract", self.tesseract)
        form.addRow("pdftoppm", self.pdftoppm)
        self.ocr = QCheckBox("استفاده از OCR برای صفحات تصویری PDF")
        form.addRow(self.ocr)
        tools.layout.addLayout(form)
        self.tool_status = label("OCR خاموش است.", "muted")
        tools.layout.addWidget(self.tool_status)
        self.body.addWidget(tools)

        evidence = Panel("شواهد اختیاری تصاویر")
        self.embedded_images = QCheckBox("بررسی گواه منشأ تصاویر تعبیه‌شده")
        evidence.layout.addWidget(self.embedded_images)
        self.embedded_status = label("برای این بررسی، اعتبارسنج محلی C2PA باید پیکربندی شود.", "muted")
        evidence.layout.addWidget(self.embedded_status)
        self.body.addWidget(evidence)

        diagnostics = Panel("درباره و عیب‌یابی", "نسخهٔ برنامه، سلامت مدل‌ها و وضعیت ابزارهای محلی؛ گزارش عیب‌یابی شامل متن مقاله یا مسیر فایل‌ها نیست.")
        self.release_info = label("نسخهٔ نمایشی استاد", "muted")
        diagnostics.layout.addWidget(self.release_info)
        actions = QHBoxLayout()
        self.refresh_diagnostics = button("به‌روزرسانی وضعیت")
        self.export_diagnostics = button("ذخیره گزارش سامانه")
        self.open_user_guide = button("راهنمای استفاده")
        actions.addWidget(self.refresh_diagnostics)
        actions.addWidget(self.export_diagnostics)
        actions.addWidget(self.open_user_guide)
        actions.addStretch(1)
        diagnostics.layout.addLayout(actions)
        self.diagnostics = QPlainTextEdit()
        self.diagnostics.setReadOnly(True)
        self.diagnostics.setMaximumHeight(240)
        self.diagnostics.setLayoutDirection(Qt.LeftToRight)
        self.diagnostics.setLineWrapMode(QPlainTextEdit.NoWrap)
        diagnostics_font = self.diagnostics.font()
        diagnostics_font.setFamily("Consolas")
        self.diagnostics.setFont(diagnostics_font)
        self.diagnostics.setAccessibleName("وضعیت فنی و توانمندی‌های برنامه")
        diagnostics.layout.addWidget(self.diagnostics)
        self.body.addWidget(diagnostics)

        shortcuts = Panel("میانبرهای صفحه‌کلید", "Ctrl+O  انتخاب فایل   ·   Ctrl+N  تحلیل جدید   ·   Ctrl+F  جست‌وجو   ·   Ctrl+S  خروجی   ·   Esc  لغو پردازش")
        self.body.addWidget(shortcuts)
        self.body.addStretch(1)


class MethodPage(Page):
    def __init__(self) -> None:
        super().__init__("روش‌شناسی")
        content = (
            ("شواهد منشأ فایل", "نام سازندهٔ PDF یا Word، نسخه نرم‌افزار و زمان‌های ثبت‌شده اطلاعات زمینه‌ای هستند. ارزش استنادی امضای دیجیتال به اعتبار امضا، زنجیره اعتماد و محدودهٔ ادعای ثبت‌شده وابسته است. فقدان گواه قابل بررسی منشأ متن را مشخص نمی‌کند."),
            ("برآورد آماری سبک", "مدل به الگوهای سبک در داده آموزش حساس است. رشته علمی، ترجمه، ویرایش و استخراج ناقص ممکن است نتیجه را تغییر دهند. نتیجه نامشخص به بازبینی نیاز دارد. امتیاز خام را برآورد سهم هوش مصنوعی از متن تلقی نکنید."),
            ("کیفیت علمی", "بررسی قاعده‌محور نشانه‌های ساختار و قالب ارجاعات را ثبت می‌کند. اعتبار روش تحقیق، صحت منابع و استدلال علمی نیاز به داوری متخصص دارند."),
            ("بازبینی انسانی", "نسخه مقاله، بخش‌های آسیب‌دیده در استخراج و زمینه رشته را بررسی کنید. نتیجه ابزار به‌تنهایی برای تصمیم تنبیهی کافی نیست. برای رسیدگی به اعتراض، فرصت توضیح و مستندات نگارش را فراهم کنید."),
            ("پردازش محلی", "تحلیل و ذخیره خروجی از روی ورودی محلی انجام می‌شود. محدودهٔ اشتراک گزارش به مسیر خروجی انتخاب‌شده بستگی دارد."),
        )
        for title, paragraph in content:
            self.body.addWidget(Panel(title, paragraph))
        self.body.addStretch(1)
