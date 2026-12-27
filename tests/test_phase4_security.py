from __future__ import annotations

import csv
import json
import socket
from zipfile import ZipFile
from pathlib import Path

import pytest

from src.application import AnalysisService
from src.document_reader import DocumentReadError, read_document, read_text
from src.report import render_html, save_json, save_segments_csv
from src.schemas import AnalysisResult, TextSegment
from src.utils import DEFAULT_SETTINGS, load_settings


def test_poisoned_or_malformed_settings_fall_back_to_bounded_values(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({
        "max_file_size_mb": 10**9,
        "minimum_words": "not-an-integer",
        "minimum_segment_words": 2_000,
        "segment_max_words": 100,
        "model_dir": "\u0000bad-path",
        "trusted_model_hashes": {"fa": "not-a-digest", "en": "a" * 64, "unknown": "b" * 64},
        "academic_model_metadata_hashes": ["unexpected"],
        "extra_option": "ignored",
    }), encoding="utf-8")
    settings = load_settings(path)
    assert settings["max_file_size_mb"] == DEFAULT_SETTINGS["max_file_size_mb"]
    assert settings["minimum_words"] == DEFAULT_SETTINGS["minimum_words"]
    assert settings["minimum_segment_words"] == 2_000
    assert settings["segment_max_words"] == 2_000
    assert settings["model_dir"] == "models"
    assert settings["trusted_model_hashes"] == {"en": "a" * 64}
    assert settings["academic_model_metadata_hashes"] == {}
    assert "extra_option" not in settings

    path.write_bytes(b"\xff\xfe\x00")
    assert load_settings(path) == DEFAULT_SETTINGS


def test_settings_file_size_limit_is_fail_closed(tmp_path):
    path = tmp_path / "huge-settings.json"
    path.write_text(" " * (64 * 1024 + 1), encoding="utf-8")
    assert load_settings(path) == DEFAULT_SETTINGS


def test_input_snapshot_rejects_symbolic_links_when_supported(tmp_path):
    source = tmp_path / "source.txt"
    link = tmp_path / "linked.txt"
    source.write_text("Synthetic content behind a link.", encoding="utf-8")
    try:
        link.symlink_to(source)
    except (OSError, NotImplementedError):
        pytest.skip("Windows account cannot create test symbolic links")
    with pytest.raises(DocumentReadError, match="مسیر باید یک فایل محلی"):
        read_document(link)


def test_input_snapshot_rejects_file_changed_during_read(tmp_path, monkeypatch):
    target = tmp_path / "changing.txt"
    target.write_text("Original synthetic content.", encoding="utf-8")
    original_open = Path.open

    class ChangedDuringRead:
        def __init__(self, handle):
            self.handle = handle

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.handle.close()

        def fileno(self):
            return self.handle.fileno()

        def read(self, size):
            with original_open(target, "wb") as writer:
                writer.write(b"Replaced during read.")
            return self.handle.read(size)

    def intercepted_open(path, *args, **kwargs):
        handle = original_open(path, *args, **kwargs)
        if path == target and args and args[0] == "rb":
            return ChangedDuringRead(handle)
        return handle

    monkeypatch.setattr(Path, "open", intercepted_open)
    with pytest.raises(DocumentReadError, match="فایل هنگام خواندن تغییر کرد"):
        read_document(target)


def test_external_docx_relationship_is_never_followed(tmp_path, monkeypatch):
    docx = pytest.importorskip("docx")
    source = tmp_path / "base.docx"
    destination = tmp_path / "external-link.docx"
    document = docx.Document()
    document.add_paragraph("Synthetic text for an offline relationship check.")
    document.save(source)
    with ZipFile(source) as original, ZipFile(destination, "w") as changed:
        for item in original.infolist():
            content = original.read(item.filename)
            if item.filename == "word/_rels/document.xml.rels":
                content = content.replace(
                    b"</Relationships>",
                    b'<Relationship Id="rId999" '
                    b'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" '
                    b'Target="https://127.0.0.1:9/should-not-be-requested" TargetMode="External"/>'
                    b"</Relationships>",
                )
            changed.writestr(item, content)

    def forbidden(*_args, **_kwargs):
        pytest.fail("document parser attempted a network operation")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    extracted = read_document(destination)
    assert "Synthetic text" in extracted.raw_text


def test_offline_analysis_and_exports_contain_no_untrusted_markup(tmp_path, monkeypatch):
    def forbidden(*_args, **_kwargs):
        pytest.fail("local analysis attempted a network operation")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    article = "Research notes " * 100 + "<script>alert(1)</script>"
    document = read_text(article)
    result = AnalysisService().analyze_document(document)
    result.review_notes = "<img src='https://127.0.0.1:9/pixel'>"
    html = render_html(result)
    assert "<script>" not in html and "<img " not in html

    csv_result = AnalysisResult("txt", "en", 20, 5, "analyzed", "inconclusive", None, "none")
    csv_result.segments.append(TextSegment(1, "private text", "en", 5, True, limitation=" \t=cmd|calc"))
    csv_path = tmp_path / "segments.csv"
    save_segments_csv(csv_result, csv_path)
    with csv_path.open(encoding="utf-8-sig", newline="") as stream:
        row = next(csv.DictReader(stream))
    assert row["limitation"].startswith("'")
    assert b"private text" not in csv_path.read_bytes()

    json_path = tmp_path / "report.json"
    save_json(result, json_path)
    assert article not in json_path.read_text(encoding="utf-8")
