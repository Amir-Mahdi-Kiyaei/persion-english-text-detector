from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NumberObject, TextStringObject

from src.document_reader import read_document, read_text
from tests.test_document_ingestion import _pdf_fixture


def test_known_text_and_docx_fixture_extraction_agreement(tmp_path):
    expected = "Synthetic expected content for extraction verification."
    text = read_text(expected)
    assert text.raw_text == expected
    assert text.word_count == 6

    path = tmp_path / "reference.docx"
    document = Document()
    document.add_paragraph(expected)
    document.save(path)
    extracted = read_document(path)
    assert extracted.raw_text == expected
    assert extracted.word_count == 6


def test_known_pdf_fixture_extracts_exact_stream_ordered_text(tmp_path):
    path = Path(tmp_path) / "reference.pdf"
    _pdf_fixture(path)
    expected = "Introduction Left-column text. Right-column text. References Reference sample."
    extracted = read_document(path)
    assert " ".join(extracted.raw_text.split()) == expected
    assert extracted.word_count == 10


def _write_unicode_pdf(path: Path, text: str) -> None:
    writer = PdfWriter()
    page = writer.add_blank_page(612, 792)
    mappings = sorted(set(text), key=ord)
    cmap = (
        "/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
        "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n"
        "/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n"
        "1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n"
        f"{len(mappings)} beginbfchar\n"
        + "\n".join(f"<{ord(character):04X}> <{ord(character):04X}>" for character in mappings)
        + "\nendbfchar\nendcmap\nCMapName currentdict /CMap defineresource pop\nend\nend\n"
    )
    unicode_map = DecodedStreamObject()
    unicode_map.set_data(cmap.encode("ascii"))
    system_info = DictionaryObject({
        NameObject("/Registry"): TextStringObject("Adobe"),
        NameObject("/Ordering"): TextStringObject("Identity"),
        NameObject("/Supplement"): NumberObject(0),
    })
    descendant = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/CIDFontType2"),
        NameObject("/BaseFont"): NameObject("/SyntheticPersian"),
        NameObject("/CIDSystemInfo"): system_info,
        NameObject("/DW"): NumberObject(1000),
    })
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type0"),
        NameObject("/BaseFont"): NameObject("/SyntheticPersian"),
        NameObject("/Encoding"): NameObject("/Identity-H"),
        NameObject("/DescendantFonts"): ArrayObject([writer._add_object(descendant)]),
        NameObject("/ToUnicode"): writer._add_object(unicode_map),
    })
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)}),
    })
    stream = DecodedStreamObject()
    # PDF text extraction applies its RTL run handling to the stored glyph
    # sequence; encode this synthetic run in visual order so the logical text
    # returned by the reader matches the fixture reference.
    hex_text = text[::-1].encode("utf-16-be").hex().upper()
    stream.set_data(f"BT /F1 12 Tf 40 740 Td <{hex_text}> Tj ET".encode("ascii"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    writer.write(path)


def test_known_persian_pdf_fixture_extracts_unicode_text(tmp_path):
    expected = "پژوهشگران داده‌های نمونه را با روش کنترل‌شده بررسی کردند. " * 12
    path = tmp_path / "reference-fa.pdf"
    _write_unicode_pdf(path, expected)
    extracted = read_document(path)
    # pypdf relocates terminal punctuation in its RTL extraction heuristic;
    # compare the complete logical letter/number stream and count separately.
    assert re.sub(r"[\s\W]+", "", extracted.raw_text) == re.sub(r"[\s\W]+", "", expected)
    assert extracted.word_count == 108
