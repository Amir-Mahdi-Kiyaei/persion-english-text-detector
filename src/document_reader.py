"""Bounded local ingestion of PDF, DOCX, TXT and pasted text."""

from __future__ import annotations

import base64
import io
import json
import os
import re
import stat
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path, PurePosixPath
from time import monotonic
from xml.etree import ElementTree
from zipfile import ZipFile

from ._document_process import run_document_process
from .document_ocr import OcrProvider, OcrUnavailable
from .document_structure import (
    DETECTION_SECTIONS, DOI_PATTERN, DocumentSection, SourceBlock, line_blocks, structure_text,
)
from .english_preprocess import normalize_english
from .language_detector import detect_language
from .operations import OperationCancelled, check_cancelled
from .paths import executable_directory, resource_path
from .release_info import PDF_WORKER_EXECUTABLE
from .persian_preprocess import normalize_persian
from .utils import count_words

DEFAULT_MAX_BYTES = 10 * 1024 * 1024
MAX_DOCUMENT_CHARACTERS = 2_000_000
MAX_SOURCE_BLOCKS = 60_000
MAX_ZIP_MEMBERS = 2_000
MAX_ZIP_MEMBER_BYTES = 12 * 1024 * 1024
MAX_ZIP_EXPANDED_BYTES = 40 * 1024 * 1024
MAX_ZIP_RATIO = 250
MAX_EMBEDDED_IMAGES = 12
MAX_IMAGE_BYTES = 2 * 1024 * 1024
MAX_EMBEDDED_IMAGE_BYTES = 6 * 1024 * 1024
PDF_HEADER = re.compile(rb"%PDF-[12]\.\d")
ZIP_HEADER = b"PK\x03\x04"
OLE_HEADER = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
NON_TEXT_HEADERS = (ZIP_HEADER, OLE_HEADER, b"\x89PNG", b"\xff\xd8\xff", b"\x1f\x8b", b"GIF87a", b"GIF89a")
INVALID_TEXT_CONTROLS = re.compile(r"[\x00-\x08\x0b\x0e-\x1f]")
FILENAME_TYPES = {".txt": "txt", ".docx": "docx", ".pdf": "pdf"}


class DocumentReadError(RuntimeError):
    """A user-facing error with no input content in its message."""


@dataclass(frozen=True)
class DocumentPage:
    number: int
    text: str
    source: str
    ocr_text: str = ""
    ocr_mean_word_confidence: float | None = None


@dataclass(frozen=True)
class EmbeddedImage:
    location: str
    page: int | None
    media_type: str
    file_hash: str
    data: bytes = field(repr=False)


@dataclass
class DocumentReadResult:
    input_type: str
    source_name: str
    raw_text: str
    cleaned_text: str
    warnings: list[str] = field(default_factory=list)
    file_hash: str = ""
    source_path: Path | None = field(default=None, repr=False)
    page_count: int | None = None
    extraction_quality: str = "text_available"
    scanned: bool = False
    sections: list[DocumentSection] = field(default_factory=list)
    pages: list[DocumentPage] = field(default_factory=list)
    metadata: dict[str, dict[str, str]] = field(default_factory=dict)
    images: list[EmbeddedImage] = field(default_factory=list, repr=False)

    @property
    def document_id(self) -> str:
        return self.file_hash

    @property
    def word_count(self) -> int:
        return count_words(self.raw_text)

    @property
    def language(self) -> str:
        return detect_language(self.raw_text)

    @property
    def detection_text(self) -> str:
        if not self.sections:
            return self.raw_text if not self.pages else ""
        extracted_pages = {page.number for page in self.pages if page.source == "text"}
        source_sections = [section for section in self.sections if section.page is None or section.page in extracted_pages]
        body = [section.text for section in source_sections if section.kind in DETECTION_SECTIONS]
        if not body:
            body = [section.text for section in source_sections if section.kind == "abstract"]
        return "\n\n".join(body)

    @property
    def ocr_text(self) -> str:
        return "\n\n".join(page.ocr_text for page in self.pages if page.ocr_text)

    @property
    def doi_candidates(self) -> list[str]:
        return list(dict.fromkeys(match.rstrip(".;:,") for match in DOI_PATTERN.findall(self.raw_text)))


def _snapshot(path: Path, max_bytes: int, cancelled: Callable[[], bool] | None) -> bytes:
    check_cancelled(cancelled)
    if max_bytes < 1:
        raise DocumentReadError("سقف حجم فایل باید مثبت باشد.")
    if str(path).startswith("\\\\"):
        raise DocumentReadError("مسیر باید یک فایل محلی قابل خواندن باشد.")
    try:
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode) or path.is_symlink() or (
            hasattr(path, "is_junction") and path.is_junction()
        ):
            raise DocumentReadError("مسیر باید یک فایل محلی قابل خواندن باشد.")
        with path.open("rb") as handle:
            opened = os.fstat(handle.fileno())
            if (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino):
                raise DocumentReadError("فایل هنگام بازشدن تغییر کرد؛ دوباره آن را انتخاب کنید.")
            data = handle.read(max_bytes + 1)
            after = os.fstat(handle.fileno())
            if (opened.st_dev, opened.st_ino, opened.st_size, opened.st_mtime_ns) != (
                after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns
            ):
                raise DocumentReadError("فایل هنگام خواندن تغییر کرد؛ دوباره آن را انتخاب کنید.")
    except DocumentReadError:
        raise
    except OSError as exc:
        raise DocumentReadError("خواندن فایل ممکن نیست.") from exc
    check_cancelled(cancelled)
    if len(data) > max_bytes:
        raise DocumentReadError(f"حجم فایل از سقف مجاز ({max_bytes:,} بایت) بیشتر است.")
    return data


def _decoded_text(data: bytes) -> tuple[str, list[str]]:
    if PDF_HEADER.search(data[:1024]) or data.startswith(NON_TEXT_HEADERS):
        raise DocumentReadError("محتوای فایل با قالب TXT سازگار نیست.")
    warnings: list[str] = []
    try:
        if data.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
            raw = data.decode("utf-32")
        elif data.startswith((b"\xff\xfe", b"\xfe\xff")):
            raw = data.decode("utf-16")
        else:
            raw = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        if INVALID_TEXT_CONTROLS.search(data.decode("latin-1")):
            raise DocumentReadError("محتوای دودویی با قالب TXT سازگار نیست.")
        try:
            from charset_normalizer import from_bytes

            match = from_bytes(data).best()
        except ImportError:
            match = None
        if match is None or not match.encoding:
            raise DocumentReadError("encoding فایل TXT قابل تشخیص نیست. فایل UTF-8 ارائه کنید.") from None
        raw = str(match)
        warnings.append(f"متن با encoding احتمالی {match.encoding} خوانده شد. نتیجه را بررسی کنید.")
    if INVALID_TEXT_CONTROLS.search(raw):
        raise DocumentReadError("فایل TXT دارای نویسه‌های کنترلی نامعتبر است.")
    return raw, warnings


def _finish(
    input_type: str,
    source_name: str,
    data: bytes,
    blocks: list[SourceBlock],
    *,
    path: Path | None = None,
    warnings: list[str] | None = None,
    pages: list[DocumentPage] | None = None,
    metadata: dict[str, dict[str, str]] | None = None,
    images: list[EmbeddedImage] | None = None,
    allow_empty: bool = False,
    cancelled: Callable[[], bool] | None = None,
) -> DocumentReadResult:
    if len(blocks) > MAX_SOURCE_BLOCKS or sum(len(block.text) for block in blocks) > MAX_DOCUMENT_CHARACTERS:
        raise DocumentReadError("متن سند از سقف مجاز استخراج بیشتر است.")
    check_cancelled(cancelled)
    raw, sections = structure_text(blocks)
    source_pages = pages or []
    scanned = any(page.source == "image" for page in source_pages)
    incomplete = any(page.source in {"image", "unreadable"} for page in source_pages)
    has_ocr = any(page.ocr_text for page in source_pages)
    cleaned = normalize_persian(raw) if any("\u0600" <= character <= "\u06ff" for character in raw) else normalize_english(raw)
    if raw.strip() and (pages is None or any(page.source == "text" for page in source_pages)):
        extraction_quality = "partial" if incomplete or raw.count("\ufffd") > max(2, len(raw) // 100) else "text_available"
    else:
        extraction_quality = "ocr_only" if has_ocr else "no_text"
        if not allow_empty and not has_ocr:
            message = (
                "این فایل PDF احتمالاً اسکن‌شده یا فاقد متن قابل استخراج است."
                if input_type == "pdf" else "سند متن قابل استخراج ندارد."
            )
            raise DocumentReadError(message)
    check_cancelled(cancelled)
    return DocumentReadResult(
        input_type=input_type,
        source_name=source_name,
        raw_text=raw,
        cleaned_text=cleaned,
        warnings=warnings or [],
        file_hash=sha256(data).hexdigest(),
        source_path=path.absolute() if path is not None else None,
        page_count=len(source_pages) if pages is not None else None,
        extraction_quality=extraction_quality,
        scanned=scanned,
        sections=sections,
        pages=source_pages,
        metadata=metadata or {},
        images=images or [],
    )


def _checked_line_blocks(raw_text: str, location: str, page: int | None = None) -> list[SourceBlock]:
    if len(raw_text) > MAX_DOCUMENT_CHARACTERS:
        raise DocumentReadError("متن سند از سقف مجاز استخراج بیشتر است.")
    blocks = line_blocks(raw_text, location, page)
    if len(blocks) > MAX_SOURCE_BLOCKS:
        raise DocumentReadError("تعداد سطرها از سقف مجاز استخراج بیشتر است.")
    return blocks


def read_text(
    text: str, *, max_bytes: int = DEFAULT_MAX_BYTES, source_name: str = "", allow_empty: bool = False,
    cancelled: Callable[[], bool] | None = None,
) -> DocumentReadResult:
    check_cancelled(cancelled)
    try:
        data = text.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise DocumentReadError("متن دارای نویسهٔ یونیکد نامعتبر است.") from exc
    if len(data) > max_bytes:
        raise DocumentReadError("حجم متن از سقف مجاز بیشتر است.")
    if INVALID_TEXT_CONTROLS.search(text):
        raise DocumentReadError("متن دارای نویسه‌های کنترلی نامعتبر است.")
    return _finish("text", source_name, data, _checked_line_blocks(text, "text"), allow_empty=allow_empty, cancelled=cancelled)


def read_txt(
    path: str | Path, max_bytes: int = DEFAULT_MAX_BYTES, *, allow_empty: bool = False,
    cancelled: Callable[[], bool] | None = None,
) -> DocumentReadResult:
    file_path = Path(path)
    data = _snapshot(file_path, max_bytes, cancelled)
    text, warnings = _decoded_text(data)
    return _finish(
        "txt", file_path.name, data, _checked_line_blocks(text, file_path.name), path=file_path,
        warnings=warnings, allow_empty=allow_empty, cancelled=cancelled,
    )


def _validate_docx(archive: ZipFile) -> None:
    members = archive.infolist()
    if len(members) > MAX_ZIP_MEMBERS:
        raise DocumentReadError("تعداد اجزای DOCX از سقف مجاز بیشتر است.")
    sizes = 0
    names: set[str] = set()
    for member in members:
        name = member.filename
        key = name.casefold()
        if key in names or "\\" in name or ":" in name or PurePosixPath(name).is_absolute() or ".." in PurePosixPath(name).parts:
            raise DocumentReadError("بسته DOCX مسیر یا نام داخلی نامعتبر دارد.")
        names.add(key)
        if key.endswith(("/vbaproject.bin", "/vbadata.xml")) or member.flag_bits & 1:
            raise DocumentReadError("بسته DOCX ماکرو یا اجزای رمزدار دارد.")
        sizes += member.file_size
        if (
            member.file_size > MAX_ZIP_MEMBER_BYTES
            or sizes > MAX_ZIP_EXPANDED_BYTES
            or member.file_size > MAX_ZIP_RATIO * max(member.compress_size, 1)
        ):
            raise DocumentReadError("حجم بازشدهٔ DOCX از سقف مجاز بیشتر است.")
    if not {"[content_types].xml", "word/document.xml"}.issubset(names):
        raise DocumentReadError("بسته ZIP محتوای مورد انتظار DOCX را ندارد.")
    types = archive.read("[Content_Types].xml")
    if b"macroenabled" in types.lower():
        raise DocumentReadError("سندهای Word دارای ماکرو پشتیبانی نمی‌شوند.")


def _optional_xml(archive: ZipFile, name: str):
    try:
        xml = archive.read(name)
    except KeyError:
        return None
    if re.search(rb"<!\s*(?:doctype|entity)\b", xml.replace(b"\x00", b""), re.IGNORECASE):
        raise ValueError("Unsupported XML declaration")
    return ElementTree.fromstring(xml)


def _docx_metadata(archive: ZipFile) -> tuple[dict[str, dict[str, str]], bool]:
    result: dict[str, dict[str, str]] = {}
    incomplete = False
    for container, name in (
        ("DOCX core", "docProps/core.xml"),
        ("DOCX app", "docProps/app.xml"),
        ("DOCX custom", "docProps/custom.xml"),
    ):
        try:
            root = _optional_xml(archive, name)
        except (ElementTree.ParseError, ValueError):
            incomplete = True
            continue
        if root is None:
            continue
        values: dict[str, str] = {}
        for node in list(root)[:40]:
            label = node.get("name") if container == "DOCX custom" else node.tag.rsplit("}", 1)[-1]
            value = " ".join(part.strip() for part in node.itertext() if part.strip())
            if label and value:
                values[label[:100]] = value[:1024]
        if values:
            result[container] = values
    return result, incomplete


def _docx_images(archive: ZipFile) -> tuple[list[EmbeddedImage], bool]:
    images: list[EmbeddedImage] = []
    total_bytes = 0
    for info in archive.infolist():
        name = info.filename
        if not name.startswith("word/media/") or Path(name).suffix.casefold() not in {".jpg", ".jpeg", ".png"}:
            continue
        if info.file_size > MAX_IMAGE_BYTES:
            continue
        data = archive.read(name)
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            media_type = "image/png"
        elif data.startswith(b"\xff\xd8\xff"):
            media_type = "image/jpeg"
        else:
            continue
        total_bytes += len(data)
        if len(images) >= MAX_EMBEDDED_IMAGES or total_bytes > MAX_EMBEDDED_IMAGE_BYTES:
            return images, True
        images.append(EmbeddedImage(name, None, media_type, sha256(data).hexdigest(), data))
    return images, False


def _docx_contents(
    data: bytes, cancel: Callable[[], bool] | None, timeout: float, inspect_images: bool,
) -> tuple[list[SourceBlock], dict[str, dict[str, str]], list[str], list[EmbeddedImage]]:
    try:
        from docx import Document
        from docx.oxml.ns import qn
        from docx.table import Table
        from docx.text.paragraph import Paragraph
    except ImportError as exc:
        raise DocumentReadError("برای خواندن DOCX، بسته python-docx نصب نیست.") from exc
    deadline = monotonic() + timeout
    warnings: list[str] = []
    blocks: list[SourceBlock] = []
    length = 0

    def checkpoint() -> None:
        check_cancelled(cancel)
        if monotonic() >= deadline:
            raise DocumentReadError("مهلت استخراج DOCX به پایان رسید.")

    def append(text: str, location: str, hint: str = "") -> None:
        nonlocal length
        if text.strip():
            length += len(text) + 1
            if length > MAX_DOCUMENT_CHARACTERS or len(blocks) >= MAX_SOURCE_BLOCKS:
                raise DocumentReadError("متن سند از سقف مجاز استخراج بیشتر است.")
            blocks.append(SourceBlock(text.strip() + "\n", location, hint=hint))

    try:
        with ZipFile(io.BytesIO(data)) as archive:
            _validate_docx(archive)
            checkpoint()
            document = Document(io.BytesIO(data))
            for index, element in enumerate(document.element.body, start=1):
                checkpoint()
                location = f"word/document.xml#block-{index}"
                if element.tag == qn("w:p"):
                    paragraph = Paragraph(element, document)
                    style = paragraph.style.name.casefold() if paragraph.style is not None else ""
                    hint = next(
                        (kind for prefix, kind in (("heading", "heading"), ("title", "title"), ("quote", "quote"),
                                                   ("intense quote", "quote"), ("caption", "caption")) if style.startswith(prefix)),
                        "",
                    )
                    append(paragraph.text, location, hint)
                elif element.tag == qn("w:tbl"):
                    for row_index, row in enumerate(Table(element, document).rows, start=1):
                        checkpoint()
                        # Merged cells are represented more than once by python-docx.
                        cells = dict.fromkeys(cell._tc for cell in row.cells)
                        text = ["\n".join(Paragraph(p, document).text for p in cell.p_lst) for cell in cells]
                        if any(value.strip() for value in text):
                            append(" | ".join(value.strip() for value in text), f"{location}/row-{row_index}", "table")
                elif element.tag != qn("w:sectPr"):
                    message = "برخی اجزای پیچیدهٔ DOCX در پیش‌نمایش متن گنجانده نشد."
                    if message not in warnings:
                        warnings.append(message)

            metadata, metadata_incomplete = _docx_metadata(archive)
            if metadata_incomplete:
                warnings.append("بخشی از فرادادهٔ DOCX خوانده نشد.")
            extras = [
                name for name in archive.namelist()
                if re.fullmatch(r"word/(header\d+|footer\d+|footnotes|endnotes)\.xml", name)
            ]
            for name in extras:
                checkpoint()
                hint = "header" if "/header" in name else "footer" if "/footer" in name else "footnote"
                try:
                    root = _optional_xml(archive, name)
                except (ElementTree.ParseError, ValueError):
                    warnings.append("بخشی از پاورقی یا سربرگ و پابرگ DOCX خوانده نشد.")
                    continue
                if root is not None:
                    for index, paragraph in enumerate(root.iter(qn("w:p")), start=1):
                        checkpoint()
                        text = "".join(node.text or "" for node in paragraph.iter(qn("w:t")))
                        append(text, f"{name}#paragraph-{index}", hint)
            if blocks:
                tail = blocks[-1]
                blocks[-1] = SourceBlock(tail.text.rstrip("\n"), tail.location, hint=tail.hint)
            if document.element.xpath(".//w:ins | .//w:del | .//w:txbxContent"):
                warnings.append("متن درون کادرها یا تغییرات ثبت‌شده در Word ممکن است کامل استخراج نشده باشد.")
            checkpoint()
            images, images_limited = _docx_images(archive) if inspect_images else ([], False)
            if images_limited:
                warnings.append("بررسی تصاویر تعبیه‌شده به سقف تعداد یا حجم رسید.")
    except (DocumentReadError, OperationCancelled):
        raise
    except Exception as exc:  # Dependencies raise different errors for invalid ZIP and XML.
        raise DocumentReadError("فایل DOCX خراب یا غیرقابل خواندن است.") from exc
    return blocks, metadata, warnings, images


def read_docx(
    path: str | Path, max_bytes: int = DEFAULT_MAX_BYTES, *, allow_empty: bool = False,
    timeout: float = 25, cancelled: Callable[[], bool] | None = None, inspect_images: bool = False,
) -> DocumentReadResult:
    file_path = Path(path)
    data = _snapshot(file_path, max_bytes, cancelled)
    if data.startswith(OLE_HEADER):
        raise DocumentReadError("فایل Word ممکن است رمزدار یا در قالب قدیمی DOC باشد.")
    if not data.startswith(ZIP_HEADER):
        raise DocumentReadError("محتوای فایل با قالب DOCX سازگار نیست.")
    blocks, metadata, warnings, images = _docx_contents(data, cancelled, timeout, inspect_images)
    return _finish("docx", file_path.name, data, blocks, path=file_path, warnings=warnings, metadata=metadata,
                   images=images, allow_empty=allow_empty, cancelled=cancelled)


def read_pdf(
    path: str | Path, max_bytes: int = DEFAULT_MAX_BYTES, *, max_pages: int = 300, timeout: float = 25,
    allow_empty: bool = False, ocr_provider: OcrProvider | None = None, cancelled: Callable[[], bool] | None = None,
    inspect_images: bool = False,
) -> DocumentReadResult:
    file_path = Path(path)
    data = _snapshot(file_path, max_bytes, cancelled)
    if not PDF_HEADER.search(data[:1024]):
        raise DocumentReadError("محتوای فایل با قالب PDF سازگار نیست.")
    try:
        if getattr(sys, "frozen", False):
            worker_path = executable_directory() / PDF_WORKER_EXECUTABLE
            if not worker_path.is_file():
                raise OSError("packaged PDF worker is unavailable")
            args = [str(worker_path)]
        else:
            args = [sys.executable, "-I", str(resource_path("src", "_document_pdf_worker.py"))]
        args.extend((str(max_pages), str(MAX_DOCUMENT_CHARACTERS),
                     str(MAX_EMBEDDED_IMAGES if inspect_images else 0)))
        extracted = json.loads(run_document_process(args, data, timeout, cancelled, max_output=24 * 1024 * 1024))
    except subprocess.TimeoutExpired as exc:
        raise DocumentReadError("مهلت استخراج PDF به پایان رسید.") from exc
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise DocumentReadError("پردازش محلی PDF متوقف شد یا فایل قابل خواندن نیست.") from exc
    if error := extracted.get("error"):
        messages = {
            "dependency": "برای خواندن PDF، بسته pypdf نصب نیست.",
            "encrypted": "فایل PDF رمزدار است. یک نسخهٔ بدون رمز ارائه کنید.",
            "page_limit": f"تعداد صفحات PDF از سقف مجاز {max_pages} بیشتر است.",
            "text_limit": "متن PDF از سقف مجاز استخراج بیشتر است.",
            "stream_limit": "حجم یک بخش بازشدهٔ PDF از سقف مجاز بیشتر است.",
        }
        raise DocumentReadError(messages.get(error, "فایل PDF خراب یا غیرقابل خواندن است."))

    pages = [DocumentPage(number, page["text"], page["source"])
             for number, page in enumerate(extracted["pages"], start=1)]
    scan_pages = [page.number for page in pages if page.source == "image"]
    warnings = ["ترتیب خواندن PDF چندستونی و متن RTL را در پیش‌نمایش بررسی کنید."] if any(page.text for page in pages) else []
    if extracted["metadata_incomplete"]:
        warnings.append("بخشی از فرادادهٔ PDF خوانده نشد.")
    if any(page.source == "unreadable" for page in pages):
        warnings.append("استخراج متن برخی صفحات PDF ناموفق بود.")
    if extracted["images_limited"]:
        warnings.append("بررسی تصاویر تعبیه‌شدهٔ PDF کامل نبود یا به سقف تعداد یا حجم رسید.")
    if scan_pages and ocr_provider is None:
        warnings.append("برخی صفحات تصویری‌اند. OCR محلی برای این تحلیل اجرا نشد.")
    if scan_pages and ocr_provider is not None:
        try:
            recognized = ocr_provider.recognize(data, scan_pages, cancelled=cancelled)
        except OcrUnavailable as exc:
            warnings.append(str(exc))
        else:
            pages = [
                DocumentPage(page.number, page.text, page.source, ocr.text, ocr.mean_word_confidence)
                if (ocr := recognized.get(page.number)) and not ocr.failed else page
                for page in pages
            ]
            if any(page.ocr_text for page in pages):
                warnings.append("متن OCR ممکن است خطا داشته باشد و فقط در پیش‌نمایش جداگانه ارائه می‌شود.")
            if any(page.number in scan_pages and not page.ocr_text for page in pages):
                warnings.append("OCR برای برخی صفحات تصویری متن قابل ارائه تولید نکرد.")
    blocks: list[SourceBlock] = []
    for page in pages:
        if page.text:
            if blocks:
                blocks.append(SourceBlock("\n\n", f"page:{page.number}", page.number))
            blocks.extend(_checked_line_blocks(page.text, f"page:{page.number}", page.number))
        check_cancelled(cancelled)
    images: list[EmbeddedImage] = []
    for image in extracted["images"]:
        payload = base64.b64decode(image["data"])
        images.append(EmbeddedImage(image["location"], image["page"], "image/jpeg", sha256(payload).hexdigest(), payload))
    return _finish("pdf", file_path.name, data, blocks, path=file_path, pages=pages, warnings=warnings,
                   metadata=extracted["metadata"], images=images, allow_empty=allow_empty, cancelled=cancelled)


def read_document(
    path: str | Path, max_bytes: int = DEFAULT_MAX_BYTES, *, allow_empty: bool = False,
    ocr_provider: OcrProvider | None = None, max_pages: int = 300, timeout: float = 25,
    cancelled: Callable[[], bool] | None = None, inspect_images: bool = False,
) -> DocumentReadResult:
    file_path = Path(path)
    input_type = FILENAME_TYPES.get(file_path.suffix.casefold())
    if input_type == "txt":
        return read_txt(file_path, max_bytes, allow_empty=allow_empty, cancelled=cancelled)
    if input_type == "docx":
        return read_docx(file_path, max_bytes, timeout=timeout, allow_empty=allow_empty, cancelled=cancelled,
                         inspect_images=inspect_images)
    if input_type == "pdf":
        return read_pdf(file_path, max_bytes, max_pages=max_pages, timeout=timeout, allow_empty=allow_empty,
                        ocr_provider=ocr_provider, cancelled=cancelled, inspect_images=inspect_images)
    raise DocumentReadError("نوع فایل پشتیبانی نمی‌شود. فقط TXT، DOCX و PDF مجاز است.")
