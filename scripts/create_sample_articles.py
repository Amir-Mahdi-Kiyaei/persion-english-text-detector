"""Regenerate the clearly synthetic, non-validation release demo documents."""

from __future__ import annotations

import textwrap
from pathlib import Path

from docx import Document
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject


ROOT = Path(__file__).resolve().parents[1]
DESTINATION = ROOT / "Sample-Articles"

PERSIAN = """عنوان: بررسی ساختگی کیفیت ثبت داده در یک ایستگاه آموزشی

چکیده
این مقاله کاملاً ساختگی برای نمایش گردش کار نرم‌افزار نوشته شده است. هیچ داده واقعی، شرکت‌کننده، دانشگاه، آزمایش یا منبع پژوهشی در تهیه آن به کار نرفته است. هدف نمونه فقط نشان دادن ورود متن فارسی، استخراج بخش‌ها و تولید گزارش محلی است. خواننده نباید آن را پژوهش معتبر یا شاهدی برای سنجش علمی طبقه‌بند تلقی کند.

مقدمه
ثبت منظم داده در یک ایستگاه آموزشی می‌تواند به فهم بهتر مراحل کار کمک کند. در این نمونه فرض می‌شود یک گروه کوچک، برگه‌های خالی را با یک الگوی از پیش تعیین‌شده مرتب می‌کند. این فرض صرفاً برای ساختن متنی شبیه گزارش دانشگاهی است و به رویداد واقعی اشاره ندارد. مسئله اصلی در این مثال، هماهنگی میان عنوان ستون‌ها، ترتیب ثبت و بازبینی دستی است. پژوهش‌های واقعی باید پرسش روشن، جامعه تعریف‌شده و مجوز مناسب داشته باشند.

روش
در سناریوی فرضی، سه نسخه کاغذی از یک فرم آموزشی کنار هم قرار می‌گیرند. یک بازبین، بدون وارد کردن نام یا داده شخصی، وجود عنوان، تاریخ فرضی و شماره ردیف را کنترل می‌کند. سپس شمارش‌ها در یک جدول ساختگی نوشته می‌شوند. هیچ اندازه‌گیری یا محاسبه‌ای در جهان واقعی انجام نشده و هیچ انسانی به‌عنوان شرکت‌کننده حضور نداشته است. این توضیح از جعل شواهد واقعی جلوگیری می‌کند.

نتایج
در داده ساختگی، هر سه فرم دارای عنوان بودند و یک فرم به بازبینی دوباره نیاز داشت. این اعداد صرفاً برای نمایش قالب جدول انتخاب شده‌اند. آن‌ها نتیجه آزمایش نیستند و برای محاسبه دقت، حساسیت، نرخ خطا یا ظرفیت دانشگاهی کاربرد ندارند. تفاوت میان مقدار نمایشی و مشاهده معتبر باید در تمام گزارش‌ها روشن بماند.

بحث
نمونه یادآوری می‌کند که ظاهر مقاله به‌تنهایی اعتبار علمی ایجاد نمی‌کند. ارزیاب باید نسخه اصلی، منشأ داده و روش را بررسی کند. ابزار نرم‌افزاری فقط می‌تواند نشانه‌هایی محدود را ثبت کند و جای داوری متخصص را نمی‌گیرد. پیش از استفاده پژوهشی، گردآوری داده با اجازه لازم و طراحی ارزیابی مستقل ضروری است.

منابع
منبع واقعی برای این تمرین وجود ندارد؛ این بخش برای نمایش ساختار مرجع افزوده شده است."""

ENGLISH = """A Synthetic Example of Record Keeping in a Teaching Station

Abstract
This entirely synthetic article demonstrates a local document review workflow. It contains no real measurements, participants, university affiliation, experiment, or scholarly source. Every detail is invented for software demonstration. The text is not research evidence and must not be used to estimate detector accuracy or to support an academic decision.

Introduction
Careful record keeping can help a teaching team understand how a small administrative process is organized. This example imagines a group arranging blank forms according to a simple template. The scenario is fictional and does not describe an actual institution. The illustrative question is whether each form contains the expected heading, a date field, and a row number. Real research would require a defined population, a justified research question, and appropriate institutional review.

Methods
In the fictional scenario, a reviewer places three blank forms beside one another. The reviewer checks the presence of headings without entering names or personal information. A second pass records illustrative counts in a small table. No person was recruited and no observation took place outside this invented narrative. The procedure is described only to give the sample the structure of an academic report. It has no empirical protocol, sampling plan, or measurement instrument.

Results
The invented table says that each of the three forms has a heading, while one item would receive another review. These values were chosen to demonstrate formatting. They are not measurements and cannot be used to calculate accuracy, sensitivity, error rates, or operational capacity. A reader should keep the distinction between a display example and verified evidence explicit in any report.

Discussion
An academic appearance does not establish scientific validity. Reviewers need to inspect the source material, the provenance of data, the method, and the limits of an analysis. A software tool can record bounded observations, but it cannot replace specialist judgment. Any future evaluation would need authorized data, a predeclared protocol, independent review, and suitable privacy protections.

References
There are no real references for this demonstration. This heading exists only to show a document section."""


def write_pdf(path: Path, text: str) -> None:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)}),
    })
    lines = [line for paragraph in text.splitlines() for line in textwrap.wrap(paragraph, width=85) or [""]]
    content_lines = []
    for line in lines:
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        content_lines.append(f"({escaped}) Tj T*")
    stream = DecodedStreamObject()
    stream.set_data(("BT /F1 9 Tf 48 744 Td 12 TL\\n" + "\\n".join(content_lines) + "\\nET").encode("ascii"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    writer.add_metadata({"/Title": "Synthetic non-validation demo document", "/Creator": "ArticleDetector sample generator"})
    writer.write(path)


def main() -> None:
    DESTINATION.mkdir(parents=True, exist_ok=True)
    (DESTINATION / "synthetic_persian_article.txt").write_text(PERSIAN, encoding="utf-8")
    docx = Document()
    for paragraph in ENGLISH.split("\n\n"):
        docx.add_paragraph(paragraph)
    docx.save(DESTINATION / "synthetic_english_article.docx")
    write_pdf(DESTINATION / "synthetic_english_article.pdf", ENGLISH)


if __name__ == "__main__":
    main()
