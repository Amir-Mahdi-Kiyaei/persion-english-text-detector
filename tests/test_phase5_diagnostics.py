from __future__ import annotations

import json
from pathlib import Path

from src.diagnostics import collect_system_diagnostics, save_system_diagnostics


def test_diagnostics_are_serializable_and_do_not_include_local_paths_or_article_content(tmp_path):
    secret_path = tmp_path / "private" / "unique-article-name.pdf"
    diagnostics = collect_system_diagnostics(
        model_dir=tmp_path / "models",
        tesseract_path=str(secret_path),
        pdftoppm_path=str(secret_path),
        exiftool_path=str(secret_path),
    )

    serialized = json.dumps(diagnostics, ensure_ascii=False)
    assert "unique-article-name.pdf" not in serialized
    assert str(tmp_path) not in serialized
    assert "article text" in diagnostics["privacy"]
    assert diagnostics["storage"]["history_encrypted"] is False
    assert set(diagnostics["models"]) == {"fa", "en"}


def test_diagnostics_export_is_utf8_json_and_atomic(tmp_path):
    target = tmp_path / "nested" / "system-diagnostics.json"
    diagnostics = collect_system_diagnostics(probe_optional_tools=False)

    save_system_diagnostics(target, diagnostics)

    assert json.loads(target.read_text(encoding="utf-8")) == diagnostics
    assert not list(target.parent.glob(".article-detector-diagnostic-*"))


def test_release_model_metadata_does_not_leak_local_dataset_paths():
    model_dir = Path(__file__).resolve().parents[1] / "models"
    for name in ("model_metadata.json", "fa_metadata.json", "en_metadata.json"):
        metadata = json.loads((model_dir / name).read_text(encoding="utf-8"))
        records = metadata.get("languages", {}).values() if "languages" in metadata else (metadata,)
        assert all(record.get("dataset_path") is None for record in records)
