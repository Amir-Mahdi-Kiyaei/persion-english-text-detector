"""Isolated, local PDF snapshot reader. Launched by document_reader.py."""

from __future__ import annotations

import base64
import io
import json
import logging
import sys


PDF_STREAM_LIMIT = 24 * 1024 * 1024
INFO_FIELDS = (
    "/Title", "/Author", "/Subject", "/Keywords", "/Creator", "/Producer",
    "/CreationDate", "/ModDate", "/Trapped",
)
XMP_FIELDS = (
    "dc_title", "dc_creator", "dc_description", "pdf_producer", "pdf_keywords",
    "xmp_creator_tool", "xmp_create_date", "xmp_modify_date",
)


def image_streams(resources, prefix: str = "", depth: int = 0):
    if resources is None or depth > 4:
        return
    xobjects = resources.get_object().get("/XObject")
    if xobjects is None:
        return
    for index, (name, ref) in enumerate(xobjects.get_object().items()):
        if index >= 100:
            break
        obj = ref.get_object()
        kind = obj.get("/Subtype")
        location = prefix + str(name)
        if kind == "/Image":
            yield location, obj
        elif kind == "/Form":
            yield from image_streams(obj.get("/Resources"), location, depth + 1)


def read_pdf(data: bytes, max_pages: int, max_characters: int, image_limit: int) -> dict:
    try:
        from pypdf import PdfReader, filters
    except ImportError:
        return {"error": "dependency"}

    for limit in (
        "ZLIB_MAX_OUTPUT_LENGTH", "LZW_MAX_OUTPUT_LENGTH", "RUN_LENGTH_MAX_OUTPUT_LENGTH",
        "JBIG2_MAX_OUTPUT_LENGTH", "MAX_DECLARED_STREAM_LENGTH", "MAX_ARRAY_BASED_STREAM_OUTPUT_LENGTH",
    ):
        if hasattr(filters, limit):
            setattr(filters, limit, PDF_STREAM_LIMIT)

    reader = PdfReader(io.BytesIO(data), strict=False)
    if reader.is_encrypted:
        return {"error": "encrypted"}
    page_tree = reader.trailer["/Root"].get("/Pages")
    if page_tree is not None:
        declared_count = page_tree.get_object().get("/Count", 0)
        if isinstance(declared_count, int) and declared_count > max_pages:
            return {"error": "page_limit"}
    if len(reader.pages) > max_pages:
        return {"error": "page_limit"}

    metadata: dict[str, dict[str, str]] = {}
    metadata_incomplete = False
    try:
        info = reader.metadata or {}
        metadata["PDF Info"] = {key[1:]: str(info[key])[:1024] for key in INFO_FIELDS if key in info and info[key]}
    except Exception:
        metadata_incomplete = True
    try:
        xmp = reader.xmp_metadata
        if xmp is not None:
            metadata["PDF XMP"] = {
                key: str(value)[:1024]
                for key in XMP_FIELDS
                if (value := getattr(xmp, key, None))
            }
    except Exception:
        metadata_incomplete = True

    pages: list[dict] = []
    images: list[dict] = []
    remaining_image_bytes = 6 * 1024 * 1024
    images_limited = False
    for number, page in enumerate(reader.pages, start=1):
        try:
            contents = page.get_contents()
            if contents is not None and len(contents.get_data()) > PDF_STREAM_LIMIT:
                return {"error": "stream_limit"}
            # pypdf's plain mode preserves its RTL handling. Layout mode does not
            # establish the reading order of columns or rotated text.
            text = (page.extract_text() or "").strip()
            has_images = len(text) < 10 and next(image_streams(page.get("/Resources")), None) is not None
        except Exception:
            pages.append({"text": "", "source": "unreadable"})
            continue
        max_characters -= len(text)
        if max_characters < 0:
            return {"error": "text_limit"}
        source = "image" if has_images else ("text" if text else "empty")
        pages.append({"text": text, "source": source})
        if image_limit and not images_limited:
            try:
                for name, stream in image_streams(page.get("/Resources")):
                    if stream.get("/Filter") not in ("/DCTDecode", ["/DCTDecode"]):
                        continue
                    payload = stream.get_data()
                    if not payload.startswith(b"\xff\xd8\xff") or len(payload) > 2 * 1024 * 1024:
                        continue
                    if len(images) >= image_limit or len(payload) > remaining_image_bytes:
                        images_limited = True
                        break
                    remaining_image_bytes -= len(payload)
                    images.append({"page": number, "location": f"page:{number}/XObject{name}",
                                   "data": base64.b64encode(payload).decode("ascii")})
            except Exception:
                images_limited = True
    return {
        "pages": pages,
        "metadata": {key: value for key, value in metadata.items() if value},
        "metadata_incomplete": metadata_incomplete,
        "images": images,
        "images_limited": images_limited,
    }


def run_worker() -> None:
    logging.disable(logging.CRITICAL)
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
    except (ImportError, OSError, ValueError):
        pass
    try:
        result = read_pdf(sys.stdin.buffer.read(), int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]))
    except Exception:
        result = {"error": "malformed"}
    sys.stdout.buffer.write(json.dumps(result, ensure_ascii=True).encode("ascii"))


if __name__ == "__main__":
    run_worker()
