from __future__ import annotations

import base64
import io
import subprocess
import sys
from hashlib import sha256
from time import monotonic
from zipfile import ZipFile

import pytest

from src.document_ocr import OcrPage, OcrUnavailable, TesseractOcr, _parse_tsv
from src.document_reader import DocumentReadError, read_document, read_text
from src._document_process import run_document_process
from src.operations import OperationCancelled, run_local_tool


def _pdf_fixture(path, *, scanned: bool = False, mixed: bool = False, encrypted: bool = False, jpeg: bytes = b""):
    pypdf = pytest.importorskip("pypdf")
    from pypdf.generic import DecodedStreamObject, DictionaryObject, EncodedStreamObject, NameObject, NumberObject

    writer = pypdf.PdfWriter()
    objects = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    writer.add_metadata({"/Creator": "Synthetic fixture", "/Title": "Text layout fixture"})
    if not scanned or mixed:
        page = writer.add_blank_page(612, 792)
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): objects})}
        )
        content = DecodedStreamObject()
        content.set_data(
            b"BT /F1 12 Tf 55 728 Td (Introduction) Tj 0 -22 Td (Left-column text.) Tj ET "
            b"BT /F1 12 Tf 335 706 Td (Right-column text.) Tj 0 -22 Td (References) Tj "
            b"0 -22 Td (Reference sample.) Tj ET"
        )
        page[NameObject("/Contents")] = writer._add_object(content)
    if scanned or mixed:
        page = writer.add_blank_page(612, 792)
        if jpeg:
            image = EncodedStreamObject()
            image._data = jpeg
            image[NameObject("/Filter")] = NameObject("/DCTDecode")
        else:
            image = DecodedStreamObject()
            image.set_data(b"\xff\x00\xff\x00")
        image.update({
            NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Image"),
            NameObject("/Width"): NumberObject(2), NameObject("/Height"): NumberObject(2),
            NameObject("/ColorSpace"): NameObject("/DeviceGray"), NameObject("/BitsPerComponent"): NumberObject(8),
        })
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/XObject"): DictionaryObject({NameObject("/Im1"): writer._add_object(image)}),
        })
        content = DecodedStreamObject()
        content.set_data(b"q 280 0 0 280 100 100 cm /Im1 Do Q")
        page[NameObject("/Contents")] = writer._add_object(content)
    if encrypted:
        writer.encrypt("test-fixture")
    writer.write(path)


def test_pasted_article_preserves_offsets_and_separates_non_body():
    raw = (
        "بررسی یک نمونه پژوهشی\n"
        "چکیده: متن آزمایشی چکیده\n"
        "مقدمه\n"
        "در این پژوهش داده‌های مشاهده‌شده بررسی شدند.\n"
        "Table 1: A synthetic caption.\n"
        "“A quoted source passage.”\n"
        "Methods\n"
        "The English methods describe a controlled comparison between two groups.\n"
        "منابع:\n"
        "A reference with DOI 10.1000/xyz.\n"
    )
    result = read_text(raw)
    assert result.raw_text == raw
    assert result.document_id == sha256(raw.encode()).hexdigest()
    assert result.input_type == "text"
    assert result.source_path is None
    assert result.language == "mixed"
    assert result.doi_candidates == ["10.1000/xyz"]
    assert [section.kind for section in result.sections] == [
        "title", "abstract", "introduction", "caption", "quote", "method", "references",
    ]
    assert {"fa", "en"}.issubset(section.language for section in result.sections)
    assert all(raw[section.start:section.end] == section.text for section in result.sections)
    assert "مشاهده‌شده" in result.detection_text
    assert "controlled comparison" in result.detection_text
    assert "caption" not in result.detection_text
    assert "quoted source" not in result.detection_text
    assert "10.1000" not in result.detection_text
    assert "آزمایشی چکیده" not in result.detection_text


def test_utf16_text_and_snapshot_identity(tmp_path):
    path = tmp_path / "sample.txt"
    data = "فارسی و English\r\n".encode("utf-16")
    path.write_bytes(data)
    result = read_document(path)
    assert result.raw_text == "فارسی و English\r\n"
    assert result.source_path == path
    assert result.file_hash == sha256(data).hexdigest()
    assert result.word_count == 3


def test_rejects_spoofed_content_and_size_limit(tmp_path):
    path = tmp_path / "sample.txt"
    path.write_bytes(b"abcdefghij")
    with pytest.raises(DocumentReadError, match="10|9"):
        read_document(path, 9)
    path.write_bytes(b"%PDF-1.7\nA test fixture")
    with pytest.raises(DocumentReadError, match="TXT"):
        read_document(path)
    path.write_bytes(b"\x00\x00\xfe\xff\x00\x00\x00\x00")
    with pytest.raises(DocumentReadError, match="TXT"):
        read_document(path)


def test_docx_keeps_body_order_and_extracts_metadata_and_extra_parts(tmp_path):
    docx = pytest.importorskip("docx")
    document = docx.Document()
    document.core_properties.title = "نمونهٔ یک مقاله"
    document.add_heading("نمونهٔ یک مقاله", level=0)
    document.add_heading("مقدمه", level=1)
    document.add_paragraph("پیش از جدول")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "دادهٔ بخش اول"
    table.cell(0, 1).text = "دادهٔ بخش دوم"
    document.add_paragraph("پس از جدول")
    document.sections[0].header.paragraphs[0].text = "متن سربرگ"
    document.sections[0].footer.paragraphs[0].text = "متن پابرگ"
    path = tmp_path / "article.docx"
    document.save(path)
    result = read_document(path)
    assert result.raw_text.index("پیش از جدول") < result.raw_text.index("دادهٔ بخش اول") < result.raw_text.index("پس از جدول")
    assert {"title", "introduction", "table", "header", "footer"} == {section.kind for section in result.sections}
    assert "دادهٔ" not in result.detection_text
    assert "سربرگ" not in result.detection_text
    assert result.metadata["DOCX core"]["title"] == "نمونهٔ یک مقاله"
    assert result.page_count is None


def test_rejects_malformed_macro_and_unsafe_archive_entries(tmp_path):
    for filename, payload, message in [
        ("word/vbaProject.bin", b"", "ماکرو"),
        ("../outside.txt", b"", "نام داخلی"),
    ]:
        path = tmp_path / "not-an-article.docx"
        with ZipFile(path, "w") as archive:
            archive.writestr("[Content_Types].xml", "<Types/>")
            archive.writestr("word/document.xml", "<document/>")
            archive.writestr(filename, payload)
        with pytest.raises(DocumentReadError, match=message):
            read_document(path)
    path.write_bytes(b"PK\x03\x04truncated")
    with pytest.raises(DocumentReadError, match="خراب"):
        read_document(path)


def test_docx_expanded_size_limit_applies_before_content_parsing(tmp_path, monkeypatch):
    import src.document_reader as reader

    monkeypatch.setattr(reader, "MAX_ZIP_MEMBER_BYTES", 100)
    path = tmp_path / "large.docx"
    with ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "x" * 101)
    with pytest.raises(DocumentReadError, match="حجم بازشده"):
        read_document(path)


def test_pdf_text_two_columns_stream_order_and_metadata(tmp_path):
    path = tmp_path / "layout.pdf"
    _pdf_fixture(path)
    result = read_document(path)
    assert result.page_count == 1
    assert result.pages[0].source == "text"
    assert "Left-column text." in result.detection_text
    assert "Right-column text." in result.detection_text
    assert "Reference sample." not in result.detection_text
    assert result.sections[-1].page == 1
    assert "چندستونی" in " ".join(result.warnings)
    assert result.metadata["PDF Info"]["Creator"] == "Synthetic fixture"
    assert result.extraction_quality == "text_available"


def test_pdf_page_limit_encryption_and_deadline(tmp_path):
    path = tmp_path / "mixed.pdf"
    _pdf_fixture(path, mixed=True)
    with pytest.raises(DocumentReadError, match="تعداد صفحات"):
        read_document(path, max_pages=1)
    with pytest.raises(DocumentReadError, match="مهلت"):
        read_document(path, timeout=0.001)
    _pdf_fixture(path, encrypted=True)
    with pytest.raises(DocumentReadError, match="رمزدار"):
        read_document(path)


def test_pdf_scan_and_separate_ocr_text(tmp_path):
    class LocalTestOcr:
        def recognize(self, data, pages, *, cancelled=None):
            assert data == path.read_bytes()
            return {page: OcrPage("OCR preview only", 34.5) for page in pages}

    path = tmp_path / "scanned.pdf"
    _pdf_fixture(path, scanned=True)
    with pytest.raises(DocumentReadError, match="اسکن"):
        read_document(path)
    without_ocr = read_document(path, allow_empty=True)
    assert without_ocr.scanned
    assert without_ocr.extraction_quality == "no_text"
    assert without_ocr.pages[0].source == "image"
    with_ocr = read_document(path, ocr_provider=LocalTestOcr())
    assert with_ocr.ocr_text == "OCR preview only"
    assert with_ocr.pages[0].ocr_mean_word_confidence == 34.5
    assert with_ocr.extraction_quality == "ocr_only"
    assert with_ocr.raw_text == with_ocr.detection_text == ""
    _pdf_fixture(path, mixed=True)
    mixed = read_document(path, ocr_provider=LocalTestOcr())
    assert mixed.scanned
    assert mixed.extraction_quality == "partial"
    assert mixed.pages[1].ocr_text == "OCR preview only"
    assert "Left-column text." in mixed.detection_text
    assert "OCR preview only" not in mixed.detection_text


def test_ocr_unavailable_and_tsv_parsing(tmp_path):
    provider = TesseractOcr(tmp_path / "absent", tmp_path / "also-absent")
    assert not provider.available()
    with pytest.raises(OcrUnavailable, match="fas"):
        provider.recognize(b"", [1])
    payload = (
        "5\t1\t1\t1\t1\t1\t0\t0\t10\t10\t80.0\tسلام\n"
        "5\t1\t1\t1\t1\t2\t0\t0\t10\t10\t60.0\tworld\n"
        "5\t1\t1\t1\t2\t1\t0\t0\t10\t10\t90.0\tline\n"
    )
    result = _parse_tsv(payload.encode())
    assert result.text == "سلام world\nline"
    assert result.mean_word_confidence == pytest.approx(76.6666667)


def test_cancellation_and_empty_preflight(tmp_path):
    path = tmp_path / "empty.txt"
    path.write_bytes(b"\n")
    with pytest.raises(OperationCancelled):
        read_document(path, cancelled=lambda: True)
    with pytest.raises(DocumentReadError, match="متن"):
        read_document(path)
    assert read_document(path, allow_empty=True).extraction_quality == "no_text"


def test_embedded_docx_asset_keeps_original_bytes_only_if_requested(tmp_path):
    docx = pytest.importorskip("docx")
    payload = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAFgAI/ScLCHwAAAABJRU5ErkJggg=="
    )
    document = docx.Document()
    document.add_paragraph("Text next to an image.")
    document.add_picture(io.BytesIO(payload))
    path = tmp_path / "article.docx"
    document.save(path)
    assert read_document(path).images == []
    [asset] = read_document(path, inspect_images=True).images
    assert asset.page is None
    assert asset.location == "word/media/image1.png"
    assert asset.media_type == "image/png"
    assert asset.file_hash == sha256(payload).hexdigest()
    assert asset.data == payload


def test_embedded_pdf_jpeg_stream_keeps_original_bytes_and_page(tmp_path):
    # A minimal signature-bearing stream checks byte preservation. The reader
    # does not render or make authenticity claims about supplied JPEG data.
    payload = b"\xff\xd8\xff synthetic payload \xff\xd9"
    path = tmp_path / "figures.pdf"
    _pdf_fixture(path, mixed=True, jpeg=payload)
    assert read_document(path).images == []
    [asset] = read_document(path, inspect_images=True).images
    assert asset.page == 2
    assert asset.location == "page:2/XObject/Im1"
    assert asset.media_type == "image/jpeg"
    assert asset.file_hash == sha256(payload).hexdigest()
    assert asset.data == payload


def test_subprocess_input_output_bounds_and_real_cancellation():
    echo = [sys.executable, "-I", "-c", "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())"]
    data = b"test data" * 150_000
    assert run_document_process(echo, data, 5) == data
    with pytest.raises(subprocess.SubprocessError, match="output"):
        run_document_process(echo, data, 5, max_output=32)
    timeout_at = monotonic() + 0.15
    slow = [sys.executable, "-I", "-c", "import time; time.sleep(5)"]
    with pytest.raises(OperationCancelled):
        run_document_process(slow, data, 10, lambda: monotonic() > timeout_at)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Job Object memory limit")
def test_windows_document_child_memory_limit_terminates_oversized_worker():
    allocate = [
        sys.executable, "-I", "-c",
        "payload = bytearray(128 * 1024 * 1024); print(len(payload))",
    ]
    with pytest.raises(subprocess.SubprocessError):
        run_document_process(
            allocate, b"", 10, max_output=64 * 1024,
            memory_limit_bytes=96 * 1024 * 1024,
        )


def test_local_tool_runs_with_bounded_output_and_process_limit_hook(tmp_path, monkeypatch):
    import src.operations as operations

    calls = []
    original = operations.limit_windows_child_memory

    def tracked(process, limit_bytes=None):
        calls.append(process.pid)
        return original(process, limit_bytes) if limit_bytes is not None else original(process)

    monkeypatch.setattr(operations, "limit_windows_child_memory", tracked)
    command = [sys.executable, "-I", "-c", "import sys; sys.stdout.write('local-tool')"]
    assert run_local_tool(command, tmp_path, timeout=5, max_output=128) == b"local-tool"
    assert len(calls) == 1
