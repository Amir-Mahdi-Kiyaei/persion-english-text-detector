"""Render Persian release documentation with Qt's bidi-aware PDF writer."""

from __future__ import annotations

import html
import os
import re
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.name == "nt" and os.environ.get("WINDIR"):
    os.environ.setdefault("QT_QPA_FONTDIR", str(Path(os.environ["WINDIR"]) / "Fonts"))

from PyQt5.QtCore import QMarginsF, Qt
from PyQt5.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument, QTextOption
from PyQt5.QtWidgets import QApplication


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "release" / "Documentation"
DOCUMENTS = {
    "USER_GUIDE_FA.pdf": (ROOT / "docs" / "PROFESSOR_USER_GUIDE_FA.md", "راهنمای استفاده استاد"),
    "TECHNICAL_REPORT_FA.pdf": (ROOT / "docs" / "TECHNICAL_DEFENSE_FA.md", "گزارش فنی و سناریوی دفاع پروژه"),
    "INSTALLATION_GUIDE_FA.pdf": (ROOT / "INSTALLATION_GUIDE_FA.md", "راهنمای نصب Windows x64"),
    "LIMITATIONS_AND_ETHICS_FA.pdf": (ROOT / "docs" / "LIMITATIONS_AND_ETHICS_FA.md", "محدودیت‌های فنی، علمی و اخلاقی"),
}


def inline(value: str) -> str:
    escaped = html.escape(value, quote=False)
    escaped = re.sub(r"`([^`]+)`", r'<span class="code" dir="ltr">\1</span>', escaped)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", escaped)
    escaped = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r'<span dir="ltr">\1 · \2</span>', escaped)
    return escaped


def markdown_to_html(source: str) -> str:
    rows = source.splitlines()
    chunks: list[str] = []
    paragraph: list[str] = []
    bullets: list[str] = []
    table_rows: list[list[str]] = []
    in_code = False
    code: list[str] = []

    def flush_paragraph() -> None:
        if paragraph:
            chunks.append("<p>" + " ".join(inline(line.strip()) for line in paragraph) + "</p>")
            paragraph.clear()

    def flush_bullets() -> None:
        if bullets:
            chunks.append("<ul>" + "".join(f"<li>{inline(item)}</li>" for item in bullets) + "</ul>")
            bullets.clear()

    def flush_table() -> None:
        if table_rows:
            filtered = [row for row in table_rows if not all(re.fullmatch(r"\s*:?-{3,}:?\s*", cell) for cell in row)]
            if filtered:
                header = "<thead><tr>" + "".join(f"<th>{inline(cell)}</th>" for cell in filtered[0]) + "</tr></thead>"
                body = "<tbody>" + "".join(
                    "<tr>" + "".join(f"<td>{inline(cell)}</td>" for cell in row) + "</tr>"
                    for row in filtered[1:]
                ) + "</tbody>"
                chunks.append("<table>" + header + body + "</table>")
            table_rows.clear()

    for line in rows:
        if line.startswith("```"):
            flush_paragraph(); flush_bullets(); flush_table()
            if in_code:
                chunks.append('<pre dir="ltr">' + html.escape("\n".join(code)) + "</pre>")
                code.clear()
            in_code = not in_code
            continue
        if in_code:
            code.append(line)
            continue
        if line.startswith("|") and line.endswith("|"):
            flush_paragraph(); flush_bullets()
            table_rows.append([cell.strip() for cell in line.strip("|").split("|")])
            continue
        flush_table()
        heading = re.match(r"^(#{1,4})\s+(.+)$", line)
        if heading:
            flush_paragraph(); flush_bullets()
            level = len(heading.group(1))
            chunks.append(f"<h{level}>{inline(heading.group(2))}</h{level}>")
        elif re.match(r"^\s*[-*]\s+", line):
            flush_paragraph()
            bullets.append(re.sub(r"^\s*[-*]\s+", "", line))
        elif re.fullmatch(r"\s*[-*_]{3,}\s*", line):
            flush_paragraph(); flush_bullets()
            chunks.append("<hr/>")
        elif not line.strip():
            flush_paragraph(); flush_bullets()
        else:
            paragraph.append(line)
    flush_paragraph(); flush_bullets(); flush_table()
    if in_code and code:
        chunks.append('<pre dir="ltr">' + html.escape("\n".join(code)) + "</pre>")
    style = """
    <style>
      body { direction: rtl; text-align: right; font-family: Tahoma, 'Segoe UI', sans-serif;
             color: #1b293b; font-size: 10pt; line-height: 1.55; }
      h1 { color: #16324f; font-size: 21pt; border-bottom: 2px solid #16a39a; padding-bottom: 7pt; margin: 0 0 18pt; }
      h2 { color: #0c706c; font-size: 15pt; margin-top: 17pt; margin-bottom: 5pt; }
      h3 { color: #234464; font-size: 12pt; margin-top: 12pt; margin-bottom: 4pt; }
      h4 { color: #234464; font-size: 10.5pt; margin-top: 9pt; margin-bottom: 3pt; }
      p { margin: 4pt 0 8pt; }
      li { margin: 3pt 0; }
      ul { margin-top: 2pt; margin-bottom: 8pt; }
      .code, pre { font-family: Consolas, monospace; color: #284866; background: #eef3f8; }
      pre { padding: 8pt; white-space: pre-wrap; text-align: left; }
      table { width: 100%; border-collapse: collapse; margin: 7pt 0 12pt; }
      th { background: #e7f3f1; color: #173d4a; }
      td, th { border: 1px solid #c7d4df; padding: 5pt; }
      hr { border: 0; border-top: 1px solid #cbd7e2; margin: 12pt 0; }
    </style>
    """
    return '<html><head><meta charset="utf-8">' + style + '</head><body dir="rtl">' + "\n".join(chunks) + "</body></html>"


def render(source_path: Path, output_path: Path, title: str, application: QApplication) -> None:
    document = QTextDocument()
    option = QTextOption()
    option.setTextDirection(Qt.RightToLeft)
    document.setDefaultTextOption(option)
    document.setHtml(markdown_to_html(source_path.read_text(encoding="utf-8")))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    writer = QPdfWriter(str(output_path))
    writer.setTitle(title)
    writer.setCreator("ArticleDetector 0.4.2")
    writer.setResolution(144)
    writer.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait,
                                     QMarginsF(17, 16, 17, 17), QPageLayout.Millimeter))
    document.print_(writer)
    del writer
    application.processEvents()
    if not output_path.is_file() or output_path.stat().st_size < 500:
        raise OSError(f"PDF generation failed for {source_path.name}")


def main() -> None:
    application = QApplication.instance() or QApplication([])
    output = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else OUTPUT
    for filename, (source, title) in DOCUMENTS.items():
        render(source, output / filename, title, application)
        print(f"Generated {filename}")


if __name__ == "__main__":
    main()
