"""Capture real PyQt5 offscreen screenshots with synthetic, non-sensitive content."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from PyQt5.QtCore import QSettings
from PyQt5.QtWidgets import QApplication

from src.application import AnalysisOptions, AnalysisService
from src.document_reader import read_text
from ui.main_window import MainWindow


SAMPLE = """بررسی نمونه پژوهشی ساختگی

چکیده
این متن صرفاً برای بازبینی رابط کاربری تولید شده است و هیچ مقاله، هویت یا معیار علمی واقعی را بازنمایی نمی‌کند.

مقدمه
پژوهشگران نمونه‌های محلی را در دو بازه زمانی ثبت کردند. گزارش نتیجه، شواهد منشأ و ساختار علمی را در بخش‌های جداگانه نشان می‌دهد.

روش پژوهش
روش ساختگی از چند مشاهده محدود و یک جدول نمایشی تشکیل شده است. خوانایی، ترتیب فارسی و انگلیسی و طول صفحه برای آزمون رابط بررسی می‌شود.

یافته‌ها
این بخش محتوای مصنوعی است. هر نتیجه در برنامه به‌عنوان نیازمند بررسی انسانی نمایش داده می‌شود و داده‌ای از دانشجو استفاده نشده است.

منابع
این خط فقط جای‌نگهدار ساختگی است و ارجاع علمی محسوب نمی‌شود.
"""


def _capture(window: MainWindow, path: Path, width: int, height: int, theme: str, page: str) -> None:
    window.resize(width, height)
    window._set_theme(theme)
    window.navigate(page)
    window.show()
    QApplication.processEvents()
    QApplication.processEvents()
    if window.width() != width or window.height() != height:
        raise RuntimeError(f"window did not reach requested logical size {width}x{height}")
    if not window.grab().save(str(path), "PNG"):
        raise OSError("Qt screenshot save failed")
    window.hide()


def capture(output_dir: str | Path, font_file: str | Path | None = None) -> list[str]:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    if os.name == "nt" and os.environ.get("WINDIR"):
        os.environ.setdefault("QT_QPA_FONTDIR", str(Path(os.environ["WINDIR"]) / "Fonts"))
    application = QApplication.instance() or QApplication([])
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    document = read_text(SAMPLE, source_name="phase4-synthetic-fixture.txt")
    result = AnalysisService().analyze_document(
        document, options=AnalysisOptions(
            provenance=False, detection=True, academic_quality=True, research_mode=True,
        ),
    )
    written = []
    with TemporaryDirectory(prefix="phase4-ui-review-") as temporary:
        for width, height in ((1024, 768), (1366, 768), (1920, 1080)):
            for theme in ("light", "dark"):
                window = MainWindow(
                    preferences=QSettings(str(Path(temporary) / f"prefs-{width}-{theme}.ini"), QSettings.IniFormat),
                    history_path=Path(temporary) / f"history-{width}-{theme}.sqlite3",
                )
                window.settings_page.research_mode.setChecked(True)
                if font_file and not window.theme.set_font_file(font_file):
                    raise RuntimeError("selected local font could not be loaded")
                if font_file:
                    window.settings_page.ui_font_status.setText(
                        "فونت بارگذاری آزمایشی است و در بسته نهایی توزیع نمی‌شود."
                    )
                window.input_document = document
                window.inspection_document = document
                window._render_report(result)
                window.inspection_analysis_id = result.analysis_id
                for page in (
                    "overview", "workspace", "activity", "report", "inspector",
                    "history", "models", "settings", "method",
                ):
                    path = target / f"{page}-{width}x{height}-{theme}.png"
                    _capture(window, path, width, height, theme, page)
                    written.append(path.name)
                window.close()
                application.processEvents()
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("docs/assets/phase4/ui"))
    parser.add_argument("--font-file", type=Path, help="optional locally licensed IRANYekan font for visual review")
    arguments = parser.parse_args()
    for name in capture(arguments.output_dir, arguments.font_file):
        print(name)


if __name__ == "__main__":
    main()
