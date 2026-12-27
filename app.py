"""نقطه‌ی ورود برنامه‌ی دسکتاپ."""

from __future__ import annotations

import logging
import sys


def main() -> int:
    """برنامه را با رابط فارسی PyQt5 اجرا می‌کند."""

    if len(sys.argv) == 3 and sys.argv[1] == "--release-self-test-json":
        from src.release_self_test import run_release_self_test

        return run_release_self_test(sys.argv[2])

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    try:
        from PyQt5.QtCore import Qt
        from PyQt5.QtGui import QIcon
        from PyQt5.QtWidgets import QApplication
        from ui.main_window import MainWindow
        from src.release_info import DISPLAY_NAME, RELEASE_VERSION
        from src.paths import resource_path
    except ImportError as exc:
        print("PyQt5 نصب نیست. ابتدا دستور `python -m pip install -r requirements.txt` را اجرا کنید.")
        print(f"جزئیات: {exc}")
        return 1

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    application = QApplication(sys.argv)
    application.setApplicationName("Persian AI Writing Inspector")
    application.setApplicationDisplayName(DISPLAY_NAME)
    application.setApplicationVersion(RELEASE_VERSION)
    application.setWindowIcon(QIcon(str(resource_path("assets", "article_detector_icon.png"))))
    window = MainWindow()
    window.show()
    return application.exec_()


if __name__ == "__main__":
    raise SystemExit(main())

