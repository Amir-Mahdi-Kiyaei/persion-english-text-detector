"""Reusable desktop controls, layout and theme primitives."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from PyQt5.QtCore import QPointF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFontDatabase, QIcon, QPainter, QPainterPath, QPen, QPixmap, QTextCursor
from PyQt5.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)


LIGHT = {
    "canvas": "#F6F8FC", "surface": "#FFFFFF", "raised": "#EFF4FA",
    "text": "#142033", "muted": "#526177", "border": "#D8E2EF",
    "sidebar": "#101B2B", "active": "#223A59", "side_text": "#CCD8E7",
    "primary": "#2563EB", "primary_hover": "#1D4ED8", "on_primary": "#FFFFFF",
    "accent": "#0F766E", "accent_surface": "#E8F5F2", "focus": "#2563EB",
    "warning": "#925006", "warning_surface": "#FFF5E6", "error": "#B91C1C",
    "error_surface": "#FEF0EF", "success": "#15803D", "disabled": "#DFE6F0",
}
DARK = {
    "canvas": "#0C1422", "surface": "#142033", "raised": "#1C2A41",
    "text": "#EDF3FC", "muted": "#B5C3D6", "border": "#344760",
    "sidebar": "#090F1A", "active": "#223A59", "side_text": "#CDD8E8",
    "primary": "#7EABFF", "primary_hover": "#A1C1FF", "on_primary": "#0A1527",
    "accent": "#6EDAC8", "accent_surface": "#18383A", "focus": "#9CBEFF",
    "warning": "#F6C473", "warning_surface": "#3B3023", "error": "#FFAAA5",
    "error_surface": "#402A31", "success": "#91D8A8", "disabled": "#2A3B52",
}
DESIGN_TOKENS = {
    "button_height": "30",
    "primary_button_height": "32",
    "navigation_height": "29",
    "control_height": "29",
    "menu_item_height": "27",
}

_ICON_PATHS = {
    "article": '<path d="M6 3h8l4 4v14H6z M14 3v5h4 M9 12h6 M9 16h6"/>',
    "overview": '<rect x="4" y="4" width="6" height="6" rx="1"/><rect x="14" y="4" width="6" height="6" rx="1"/><rect x="4" y="14" width="6" height="6" rx="1"/><rect x="14" y="14" width="6" height="6" rx="1"/>',
    "workspace": '<path d="M5 6h5l2 2h7v12H5z M12 11v6 M9 14h6"/>',
    "activity": '<path d="M3 12h4l3-7 4 14 3-7h4"/>',
    "report": '<path d="M6 3h8l4 4v14H6z M14 3v5h4 M9 15l2-2 2 2 2-3"/>',
    "inspector": '<rect x="4" y="5" width="16" height="14" rx="2"/><path d="M12 5v14 M7 9h2 M7 13h2"/>',
    "history": '<path d="M4 8v4h4 M4 12a8 8 0 1 1 2 5 M12 8v5l3 2"/>',
    "models": '<rect x="7" y="7" width="10" height="10" rx="2"/><path d="M9 4v3 M15 4v3 M9 17v3 M15 17v3 M4 9h3 M4 15h3 M17 9h3 M17 15h3"/>',
    "settings": '<path d="M5 7h14 M5 12h14 M5 17h14"/><circle cx="9" cy="7" r="2" fill="currentColor"/><circle cx="15" cy="12" r="2" fill="currentColor"/><circle cx="10" cy="17" r="2" fill="currentColor"/>',
    "method": '<circle cx="12" cy="12" r="8"/><path d="M9 9a3 3 0 1 1 4 3c-1 1-1 1-1 2 M12 17h.01"/>',
    "menu": '<path d="M5 6h14 M5 12h14 M5 18h14"/>',
    "search": '<circle cx="10" cy="10" r="5"/><path d="m14 14 5 5"/>',
    "upload": '<path d="M5 15v5h14v-5 M12 4v11 M8 8l4-4 4 4"/>',
}


def icon(name: str, color: str = "#CCD8E7", size: int = 18) -> QIcon:
    shape = _ICON_PATHS[name].replace("currentColor", color)
    art = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.65" '
        f'stroke-linecap="round" stroke-linejoin="round">{shape}</svg>'
    )
    pixmap = QPixmap()
    pixmap.loadFromData(art.encode("utf-8"), "SVG")
    return QIcon(pixmap)


def label(text: str = "", role: str = "", *, wrap: bool = True) -> QLabel:
    widget = QLabel(text)
    widget.setTextFormat(Qt.PlainText)
    widget.setWordWrap(wrap)
    widget.setAlignment(Qt.AlignAbsolute | Qt.AlignRight | Qt.AlignVCenter)
    if role:
        widget.setProperty("role", role)
    return widget


def button(text: str, role: str = "") -> QPushButton:
    widget = QPushButton(text)
    widget.setCursor(Qt.PointingHandCursor)
    if role:
        widget.setProperty("role", role)
    return widget


def set_tone(widget: QWidget, tone: str) -> None:
    widget.setProperty("tone", tone)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def bidi(value: object) -> str:
    """Render an isolated filename or technical value in surrounding RTL prose."""
    return "\u2068" + str(value) + "\u2069"


def set_text_direction(editor: QPlainTextEdit, language: str) -> None:
    rtl = language in {"fa", "mixed", "unknown"}
    editor.setLayoutDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
    options = editor.document().defaultTextOption()
    options.setTextDirection(Qt.LayoutDirectionAuto)
    options.setAlignment(Qt.AlignAbsolute | (Qt.AlignRight if rtl else Qt.AlignLeft))
    editor.document().setDefaultTextOption(options)


class ThemeManager:
    def __init__(self, window: QWidget) -> None:
        self.window = window
        self.theme = "light"
        self.colors = LIGHT
        self.template = Path(__file__).with_name("styles.qss").read_text(encoding="utf-8")
        self.font_database = QFontDatabase()
        self.application_font_id = -1
        self.application_font_path = ""
        self.application_font_family = ""

    def set_font_file(self, path: str | Path | None) -> bool:
        """Load a user-selected local IranYekan font without installing or copying it."""
        if not path:
            if self.application_font_id >= 0:
                QFontDatabase.removeApplicationFont(self.application_font_id)
            self.application_font_id = -1
            self.application_font_path = ""
            self.application_font_family = ""
            self.apply(self.theme)
            return True
        try:
            font_path = Path(path).expanduser().resolve(strict=True)
            if font_path.suffix.lower() not in {".ttf", ".otf", ".ttc"}:
                return False
            if not font_path.is_file() or font_path.stat().st_size > 20 * 1024 * 1024:
                return False
            with font_path.open("rb") as handle:
                signature = handle.read(4)
            if signature not in {b"\x00\x01\x00\x00", b"OTTO", b"ttcf"}:
                return False
            resolved = str(font_path)
        except (OSError, RuntimeError, ValueError):
            return False
        font_id = QFontDatabase.addApplicationFont(resolved)
        families = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
        family = next((name for name in families if name.lower().startswith("iranyekan")), "")
        if font_id < 0 or not family:
            if font_id >= 0:
                QFontDatabase.removeApplicationFont(font_id)
            return False
        if self.application_font_id >= 0:
            QFontDatabase.removeApplicationFont(self.application_font_id)
        self.application_font_id = font_id
        self.application_font_path = resolved
        self.application_font_family = family
        self.apply(self.theme)
        return True

    def preferred_family(self) -> str:
        if self.application_font_family:
            return self.application_font_family
        installed = set(self.font_database.families())
        for family in ("IRANYekanX", "IRANYekan", "Tahoma", "Segoe UI", "Arial"):
            if family in installed:
                return family
        return ""

    def apply(self, theme: str) -> None:
        self.theme = "dark" if theme == "dark" else "light"
        self.colors = DARK if self.theme == "dark" else LIGHT
        stylesheet = self.template
        for key, color in self.colors.items():
            stylesheet = stylesheet.replace(f"@{key}@", color)
        for key, value in DESIGN_TOKENS.items():
            stylesheet = stylesheet.replace(f"@{key}@", value)
        self.window.setStyleSheet(stylesheet)
        font = self.window.font()
        font.setPointSize(10)
        family = self.preferred_family()
        if family:
            font.setFamily(family)
        self.window.setFont(font)


class AppSidebar(QFrame):
    page_changed = pyqtSignal(str)

    def __init__(self, pages: Iterable[tuple[str, str]]) -> None:
        super().__init__()
        self.setObjectName("appSidebar")
        self.setAttribute(Qt.WA_StyledBackground)
        self.page_buttons: dict[str, QPushButton] = {}
        self.collapsed = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("sidebarScroll")
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setWidgetResizable(True)
        inner = QWidget()
        inner.setObjectName("sidebarContent")
        self.scroll.setWidget(inner)
        outer.addWidget(self.scroll)
        layout = QVBoxLayout(inner)
        self.content_layout = layout
        layout.setContentsMargins(12, 20, 12, 16)
        layout.setSpacing(5)
        masthead = QHBoxLayout()
        self.brand = label("سنجش مقاله", "brand")
        masthead.addWidget(self.brand, 1)
        self.collapse_button = button("", "collapse")
        self.collapse_button.setIcon(icon("menu"))
        self.collapse_button.setAccessibleName("باز و بسته کردن نوار ناوبری")
        self.collapse_button.setToolTip(self.collapse_button.accessibleName())
        self.collapse_button.clicked.connect(self.toggle)
        masthead.addWidget(self.collapse_button)
        layout.addLayout(masthead)
        layout.addSpacing(16)
        for key, title in pages:
            nav = button(title, "nav")
            nav.setIcon(icon(key))
            nav.setToolTip(title)
            nav.setAccessibleName(title)
            nav.setCheckable(True)
            nav.setAutoExclusive(True)
            nav.clicked.connect(lambda checked, destination=key: self.page_changed.emit(destination))
            layout.addWidget(nav)
            self.page_buttons[key] = nav
        layout.addStretch(1)
        self.local_status = label("●   پردازش محلی", "sideStatus", wrap=False)
        layout.addWidget(self.local_status)
        self.setFixedWidth(208)

    def toggle(self) -> None:
        self.collapsed = not self.collapsed
        self.setFixedWidth(62 if self.collapsed else 208)
        margin = 5 if self.collapsed else 12
        self.content_layout.setContentsMargins(margin, 20, margin, 16)
        self.brand.setVisible(not self.collapsed)
        self.local_status.setVisible(not self.collapsed)
        for nav in self.page_buttons.values():
            nav.setText("" if self.collapsed else nav.accessibleName())

    def select(self, key: str) -> None:
        active = self.page_buttons[key]
        active.setChecked(True)
        self.scroll.ensureWidgetVisible(active, 0, 8)


class AppTopbar(QFrame):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("appTopbar")
        self.setAttribute(Qt.WA_StyledBackground)
        row = QHBoxLayout(self)
        row.setContentsMargins(20, 8, 20, 8)
        row.setSpacing(8)
        self.breadcrumb = label("", "breadcrumb", wrap=False)
        row.addWidget(self.breadcrumb, 1)
        self.search = button("جست‌وجو")
        self.search.setToolTip("جست‌وجو (Ctrl+F)")
        row.addWidget(self.search)
        self.theme = button("تم تیره")
        self.theme.setAccessibleName("تغییر تم")
        row.addWidget(self.theme)


class Page(QScrollArea):
    def __init__(self, title: str, summary: str = "") -> None:
        super().__init__()
        self.setObjectName("pageScroll")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.content = QWidget()
        self.setWidget(self.content)
        self.body = QVBoxLayout(self.content)
        self.body.setContentsMargins(22, 18, 22, 20)
        self.body.setSpacing(12)
        self.heading = QHBoxLayout()
        self.title = label(title, "pageTitle")
        self.heading.addWidget(self.title, 1)
        self.body.addLayout(self.heading)
        if summary:
            self.body.addWidget(label(summary, "muted"))


class Panel(QFrame):
    def __init__(self, title: str = "", summary: str = "") -> None:
        super().__init__()
        self.setObjectName("panel")
        self.setAttribute(Qt.WA_StyledBackground)
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(16, 12, 16, 12)
        self.layout.setSpacing(8)
        if title:
            self.layout.addWidget(label(title, "panelTitle"))
        if summary:
            self.layout.addWidget(label(summary, "muted"))


class MetricCard(Panel):
    def __init__(self, title: str) -> None:
        super().__init__()
        self.layout.addWidget(label(title, "muted"))
        self.value = label("۰", "metricValue")
        self.layout.addWidget(self.value)


class EvidenceCard(Panel):
    def __init__(self, title: str) -> None:
        super().__init__(title)
        self.value = label("در انتظار تحلیل", "pill")
        self.detail = label("", "muted")
        self.layout.addWidget(self.value, 0, Qt.AlignLeading)
        self.layout.addWidget(self.detail)
        self.layout.addStretch()

    def update_evidence(self, state: str, detail: str = "", tone: str = "") -> None:
        self.value.setText(state)
        self.detail.setText(detail)
        self.detail.setVisible(bool(detail))
        set_tone(self.value, tone)


class FileDropzone(QFrame):
    file_selected = pyqtSignal(str)
    invalid_drop = pyqtSignal(str)

    def __init__(self, max_mb: int) -> None:
        super().__init__()
        self.setObjectName("dropzone")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setAcceptDrops(True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 11, 16, 11)
        mark = label("", "dropIcon")
        mark.setFixedSize(40, 40)
        mark.setAlignment(Qt.AlignCenter)
        mark.setPixmap(icon("upload", "#2563EB", 22).pixmap(22, 22))
        layout.addWidget(mark)
        descriptions = QVBoxLayout()
        descriptions.addWidget(label("سند را اینجا رها کنید", "panelTitle"))
        descriptions.addWidget(label(f"PDF، DOCX یا TXT   ·   حداکثر {max_mb} مگابایت", "muted"))
        layout.addLayout(descriptions, 1)
        self.choose_button = button("انتخاب فایل", "primary")
        self.choose_button.setToolTip("انتخاب فایل (Ctrl+O)")
        layout.addWidget(self.choose_button)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            set_tone(self, "dragging")

    def dragLeaveEvent(self, event) -> None:
        set_tone(self, "")
        event.accept()

    def dropEvent(self, event) -> None:
        set_tone(self, "")
        urls = event.mimeData().urls()
        if len(urls) == 1 and urls[0].isLocalFile():
            event.acceptProposedAction()
            self.file_selected.emit(urls[0].toLocalFile())
        else:
            self.invalid_drop.emit("هر بار یک فایل محلی انتخاب کنید.")


class DocumentPreview(QPlainTextEdit):
    def __init__(self) -> None:
        super().__init__()
        self.setReadOnly(True)
        self.setMinimumHeight(224)
        self.setPlaceholderText("متن استخراج‌شده سند در اینجا نمایش داده می‌شود.")
        self.setAccessibleName("پیش‌نمایش متن استخراج‌شده")

    def show_text(self, text: str, language: str) -> None:
        set_text_direction(self, language)
        self.setPlainText(text)

    def jump_to(self, start: int, end: int) -> None:
        text = self.toPlainText()
        if not 0 <= start < end <= len(text):
            return
        cursor = self.textCursor()
        cursor.setPosition(len(text[:start].encode("utf-16-le")) // 2)
        cursor.setPosition(len(text[:end].encode("utf-16-le")) // 2, QTextCursor.KeepAnchor)
        self.setTextCursor(cursor)
        self.centerCursor()

    def find_next(self, phrase: str) -> bool:
        if not phrase:
            return False
        if self.find(phrase):
            return True
        self.moveCursor(QTextCursor.Start)
        return self.find(phrase)


def configure_table(table: QTableWidget, columns: list[str]) -> None:
    table.setColumnCount(len(columns))
    table.setHorizontalHeaderLabels(columns)
    table.horizontalHeader().setStretchLastSection(True)
    table.verticalHeader().hide()
    table.setEditTriggers(QTableWidget.NoEditTriggers)
    table.setSelectionBehavior(QTableWidget.SelectRows)
    table.setSelectionMode(QTableWidget.SingleSelection)
    table.setAlternatingRowColors(True)


class DurationChart(QWidget):
    """Recent measured analysis durations with a shared zero baseline."""

    def __init__(self) -> None:
        super().__init__()
        self.values: list[float] = []
        self.colors = LIGHT
        self.setMinimumHeight(124)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def update_data(self, values: Iterable[float], colors: dict[str, str]) -> None:
        self.values = list(values)[-12:]
        self.colors = colors
        self.setAccessibleName("زمان تحلیل‌های اخیر به ثانیه: " + ", ".join(f"{value:.2f}" for value in self.values))
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        muted = QColor(self.colors["muted"])
        painter.setPen(muted)
        if not self.values:
            painter.drawText(self.rect(), Qt.AlignCenter, "پس از تحلیل، زمان‌های واقعی اینجا نمایش داده می‌شوند.")
            return
        left, right, top, bottom = 42, self.width() - 12, 12, self.height() - 23
        maximum = max(max(self.values), 0.01)
        for ratio in (0.0, 0.5, 1.0):
            y = int(bottom - ratio * (bottom - top))
            painter.setPen(QColor(self.colors["border"]))
            painter.drawLine(left, y, right, y)
            painter.setPen(muted)
            painter.drawText(0, y - 7, left - 6, 14, Qt.AlignRight | Qt.AlignVCenter, f"{ratio * maximum:.2f}")
        dx = (right - left) / max(1, len(self.values) - 1)
        points = [
            QPointF(left + index * dx, bottom - value / maximum * (bottom - top))
            for index, value in enumerate(self.values)
        ]
        if len(points) == 1:
            points[0].setX((left + right) / 2)
        series = QPainterPath(points[0])
        for point in points[1:]:
            series.lineTo(point)
        color = QColor(self.colors["accent"])
        painter.setPen(QPen(color, 2.4))
        painter.drawPath(series)
        painter.setBrush(color)
        for point in points:
            painter.drawEllipse(point, 2.4, 2.4)
        painter.setPen(muted)
        painter.drawText(left, bottom + 3, right - left, 16, Qt.AlignRight, "جدیدترین")


def checked_option(text: str) -> QCheckBox:
    checkbox = QCheckBox(text)
    checkbox.setChecked(True)
    return checkbox
