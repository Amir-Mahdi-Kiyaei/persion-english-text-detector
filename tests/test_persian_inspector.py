from __future__ import annotations

import json

import pytest

from src.analysis_agent import AnalysisAgent
from src.dataset_loader import split_grouped_records
from src.document_reader import DocumentReadError, read_docx, read_txt
from src.inference import ModelBundle, predict
from src.language_detector import detect_language
from src.persian_preprocess import normalize_persian
from src.report import save_json, save_txt
from src.schemas import AnalysisResult, DatasetRecord
from src.text_segmentation import segment_text, split_sentences


def test_persian_normalization_preserves_zwnj() -> None:
    text = "مي‌روم و كتاب را می‌خوانم"
    normalized = normalize_persian(text)
    assert "ی" in normalized
    assert "ک" in normalized
    assert "می‌" in normalized
    assert "مي" not in normalized


def test_language_detection_and_sentences() -> None:
    assert detect_language("این یک متن فارسی است.") == "fa"
    assert detect_language("This is an English sentence.") == "en"
    assert detect_language("این متن is mixed.") == "mixed"
    assert detect_language("") == "unknown"
    assert len(split_sentences("اول؟ دوم! سوم.")) == 3


def test_segmentation_marks_short_segments_unknown() -> None:
    segments = segment_text("یک متن کوتاه.", max_words=20, min_words=10)
    assert len(segments) == 1
    assert segments[0].analyzable is False


def test_txt_utf8_bom(tmp_path) -> None:
    path = tmp_path / "input.txt"
    path.write_bytes("\ufeffسلام دنیا".encode("utf-8"))
    result = read_txt(path)
    assert result.input_type == "txt"
    assert "سلام" in result.cleaned_text


def test_docx_reads_paragraphs_and_tables(tmp_path) -> None:
    docx = pytest.importorskip("docx")
    document = docx.Document()
    document.add_paragraph("پاراگراف اول")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "ستون اول"
    table.cell(0, 1).text = "ستون دوم"
    path = tmp_path / "input.docx"
    document.save(path)
    result = read_docx(path)
    assert "پاراگراف اول" in result.raw_text
    assert "ستون اول | ستون دوم" in result.raw_text


def test_invalid_pdf_has_clear_error_or_dependency_message(tmp_path) -> None:
    path = tmp_path / "bad.pdf"
    path.write_bytes(b"not a pdf")
    with pytest.raises(DocumentReadError) as error:
        from src.document_reader import read_pdf

        read_pdf(path)
    assert "PDF" in str(error.value) or "pypdf" in str(error.value)


def test_agent_never_fakes_probability_without_model(tmp_path) -> None:
    agent = AnalysisAgent({"minimum_words": 5, "minimum_segment_words": 3, "segment_max_words": 100, "model_dir": str(tmp_path)}, tmp_path)
    result = agent.analyze("این یک متن فارسی نسبتاً طولانی برای بررسی نبود مدل معتبر است و نباید درصد ساختگی تولید کند.")
    assert result.status == "model_unavailable"
    assert result.estimated_ai_probability is None
    assert result.score_kind == "none"
    assert result.validation_status == "unvalidated"
    assert result.prediction_status == "insufficient_evidence"


def test_group_split_does_not_leak_topic_or_document() -> None:
    records = []
    for index in range(6):
        records.extend(
            [
                DatasetRecord(f"human {index}", "human", "en", "source", f"topic-{index}", f"doc-{index}", "human", "general"),
                DatasetRecord(f"ai {index}", "ai", "en", "source", f"topic-{index}", f"doc-{index}", "model", "general"),
            ]
        )
    splits = split_grouped_records(records, random_state=3)
    groups = {}
    for name, subset in splits.items():
        groups[name] = {(item.topic_id, item.document_id) for item in subset}
    assert not groups["train"] & groups["validation"]
    assert not groups["train"] & groups["test"]
    assert not groups["validation"] & groups["test"]


class _FakePipeline:
    classes_ = ["ai", "human"]

    def predict_proba(self, _texts):
        return [[0.8, 0.2]]


def test_prediction_respects_class_order() -> None:
    bundle = ModelBundle(
        _FakePipeline(),
        {
            "language": "en",
            "score_kind": "calibrated_probability",
            "calibration": {"valid": True},
            "thresholds": {"ai_threshold": 0.6, "uncertainty_margin": 0.01},
        },
    )
    prediction = predict(bundle, "This is a sufficiently ordinary sentence.", "en")
    assert prediction.estimated_ai_probability == pytest.approx(0.8)
    assert prediction.classification == "ai_like"


def test_reports_do_not_include_full_input_by_default(tmp_path) -> None:
    result = AnalysisResult("text", "fa", 10, 3, "insufficient", "inconclusive", None, "none", source_name="private.txt")
    json_path = tmp_path / "report.json"
    txt_path = tmp_path / "report.txt"
    save_json(result, json_path)
    save_txt(result, txt_path)
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert "text" not in data
    assert "private.txt" in data.get("source_name", "")
    assert "private" not in txt_path.read_text(encoding="utf-8")


def test_training_writes_real_metadata_and_calibrated_model(tmp_path) -> None:
    from training.train import train_language_model

    rows = ["text,label,language,source,topic_id,document_id,author_or_generator,domain"]
    for index in range(12):
        rows.append(f'"Human sample about topic {index} with ordinary wording.",human,en,licensed-source,topic-{index},doc-{index},human,general')
        rows.append(f'"AI sample about topic {index} with generated wording.",ai,en,licensed-source,topic-{index},doc-{index},model,general')
    data_path = tmp_path / "valid.csv"
    data_path.write_text("\n".join(rows), encoding="utf-8")
    metadata = train_language_model("en", data_path, tmp_path / "models", calibrated=True)
    assert metadata["calibration"]["valid"] is True
    assert metadata["activation_status"] == "candidate"
    assert "accuracy" in metadata["evaluation_summary"]["test"]
    assert (tmp_path / "models" / "en_pipeline.joblib").exists()


def test_training_refuses_to_replace_active_baseline(tmp_path):
    import hashlib
    from pathlib import Path
    from training.train import train_language_model

    root = Path(__file__).resolve().parents[1]
    artifact = root / "models" / "english_detector.joblib"
    before = hashlib.sha256(artifact.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="پوشه مدل فعال"):
        train_language_model("en", tmp_path / "missing.csv", root / "models")
    assert hashlib.sha256(artifact.read_bytes()).hexdigest() == before


def test_registry_allows_only_frozen_baseline_by_default():
    from src.inference import BASELINE_DIGESTS
    from src.model_registry import load_registry

    registry = load_registry()
    assert registry["models"]["fa"]["activation_status"] == "frozen_baseline"
    assert registry["models"]["en"]["activation_status"] == "frozen_baseline"
    assert registry["models"]["fa"]["sha256"] == BASELINE_DIGESTS["fa"]
    assert registry["models"]["en"]["sha256"] == BASELINE_DIGESTS["en"]


def test_prepare_datasets_adapts_hc3_like_json(tmp_path) -> None:
    source = tmp_path / "hc3.jsonl"
    source.write_text(json.dumps({"question": "q", "human_answers": ["human answer"], "chatgpt_answers": ["ai answer"], "source": "HC3"}) + "\n", encoding="utf-8")
    from training.prepare_datasets import prepare

    output = tmp_path / "prepared.csv"
    assert prepare(source, output, language="en") == 2
    assert "topic_id" in output.read_text(encoding="utf-8-sig").splitlines()[0]

