"""Render local, self-contained academic evaluation artifacts from run metadata."""

from __future__ import annotations

import csv
from html import escape
import io
import json
from pathlib import Path
from typing import Any


def _flatten(value: Any, prefix: str = "") -> list[tuple[str, Any]]:
    if isinstance(value, dict):
        rows: list[tuple[str, Any]] = []
        for key in sorted(value):
            path = f"{prefix}.{key}" if prefix else str(key)
            rows.extend(_flatten(value[key], path))
        return rows
    if isinstance(value, list):
        return [(prefix, json.dumps(value, ensure_ascii=False, separators=(",", ":")))]
    return [(prefix, value)]


def _reliability_bins(metadata: dict[str, Any]) -> list[dict[str, Any]]:
    test = metadata.get("evaluation_summary", {}).get("test", {})
    calibration = test.get("calibration", {}) if isinstance(test, dict) else {}
    bins = calibration.get("reliability_bins", []) if isinstance(calibration, dict) else []
    return [item for item in bins if isinstance(item, dict)]


def _svg_reliability(bins: list[dict[str, Any]]) -> str:
    points = []
    for item in bins:
        predicted, observed = item.get("mean_probability"), item.get("observed_ai_frequency")
        if isinstance(predicted, (int, float)) and isinstance(observed, (int, float)):
            x = 60 + 300 * max(0.0, min(1.0, float(predicted)))
            y = 360 - 300 * max(0.0, min(1.0, float(observed)))
            points.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" />')
    return (
        '<svg viewBox="0 0 400 400" role="img" aria-label="Reliability diagram">'
        '<path d="M60 360 L360 60" stroke="#78869a" stroke-dasharray="5 5" fill="none" />'
        '<path d="M60 360 H360 M60 360 V60" stroke="#35445b" fill="none" />'
        '<g fill="#1769aa">' + "".join(points) + '</g>'
        '<text x="135" y="393">Mean predicted probability</text>'
        '<text transform="translate(18 270) rotate(-90)">Observed AI frequency</text></svg>'
    )


def write_research_reports(metadata: dict[str, Any], directory: str | Path) -> dict[str, str]:
    """Write JSON, CSV, Markdown and standalone HTML without article text or paths."""
    target = Path(directory)
    target.mkdir(parents=True, exist_ok=True)
    safe_metadata = dict(metadata)
    safe_metadata.pop("dataset_path", None)
    safe_metadata.pop("source_path", None)
    data_card = safe_metadata.get("data_card")
    if isinstance(data_card, dict):
        data_card = dict(data_card)
        data_card.pop("path", None)
        data_card.pop("dataset_path", None)
        safe_metadata["data_card"] = data_card
    json_text = json.dumps(safe_metadata, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    (target / "run.json").write_text(json_text, encoding="utf-8")

    rows = _flatten(safe_metadata)
    csv_stream = io.StringIO(newline="")
    writer = csv.writer(csv_stream)
    writer.writerow(("field", "value"))
    for key, value in rows:
        rendered = json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        if isinstance(rendered, str) and rendered.lstrip().startswith(("=", "+", "-", "@")):
            rendered = "'" + rendered
        writer.writerow((key, rendered))
    (target / "metrics.csv").write_text(csv_stream.getvalue(), encoding="utf-8-sig")

    bins = _reliability_bins(safe_metadata)
    reliability_stream = io.StringIO(newline="")
    reliability_writer = csv.DictWriter(
        reliability_stream,
        fieldnames=("lower", "upper", "n", "mean_probability", "observed_ai_frequency"),
    )
    reliability_writer.writeheader()
    for item in bins:
        reliability_writer.writerow({key: item.get(key) for key in reliability_writer.fieldnames})
    (target / "reliability.csv").write_text(reliability_stream.getvalue(), encoding="utf-8-sig")

    summary_rows = []
    evaluation = safe_metadata.get("evaluation_summary", {})
    if isinstance(evaluation, dict):
        for split in ("validation", "test"):
            metrics = evaluation.get(split, {})
            if isinstance(metrics, dict):
                for key in ("n", "human_n", "ai_n", "accuracy", "macro_f1", "balanced_accuracy",
                            "false_positive_rate_on_human", "abstention_rate"):
                    if key in metrics:
                        summary_rows.append((split, key, metrics[key]))
                ranking = metrics.get("ranking")
                if isinstance(ranking, dict):
                    summary_rows.extend((split, key, value) for key, value in ranking.items())
                calibration = metrics.get("calibration")
                if isinstance(calibration, dict):
                    summary_rows.extend((split, key, calibration.get(key)) for key in ("brier_score", "ece", "roc_auc", "pr_auc_average_precision"))
        baseline = evaluation.get("majority_class_baseline", {})
        if isinstance(baseline, dict):
            for split in ("validation", "test"):
                metrics = baseline.get(split, {})
                if isinstance(metrics, dict):
                    for key in ("n", "training_majority_class", "accuracy", "macro_f1", "balanced_accuracy",
                                "false_positive_rate_on_human", "abstention_rate"):
                        if key in metrics:
                            summary_rows.append((f"majority_{split}", key, metrics[key]))
    markdown = [
        "# Local model evaluation report", "",
        "This report describes a dataset cohort and does not establish authorship or university validity.", "",
        f"- Evaluation run: `{safe_metadata.get('evaluation_run_id', 'not_recorded')}`",
        f"- Language: `{safe_metadata.get('language', 'unknown')}`",
        f"- Candidate: `{safe_metadata.get('model_name', 'unknown')}` `{safe_metadata.get('model_version', '')}`",
        f"- Scope: `{safe_metadata.get('validation_scope', 'unknown')}`",
        f"- Activation: `{safe_metadata.get('activation_status', 'candidate')}`", "",
        "| Split | Metric | Value |", "|---|---|---:|",
    ]
    markdown.extend(f"| {split} | {metric} | {value} |" for split, metric, value in summary_rows)
    if bins:
        markdown += ["", "## Calibration bins", "", "See `reliability.csv` for mean predicted probability, observed AI frequency, and sample count."]
    markdown += ["", "## Limitations", ""]
    card = safe_metadata.get("model_card", {})
    limitations = card.get("limitations", []) if isinstance(card, dict) else []
    markdown.extend(f"- {item}" for item in limitations)
    (target / "report.md").write_text("\n".join(markdown) + "\n", encoding="utf-8")

    html_rows = "".join(
        f"<tr><th>{escape(str(split))}</th><td>{escape(str(metric))}</td><td>{escape(str(value))}</td></tr>"
        for split, metric, value in summary_rows
    )
    limitation_html = "".join(f"<li>{escape(str(item))}</li>" for item in limitations)
    chart = _svg_reliability(bins) if bins else "<p>Calibration not evaluated.</p>"
    html = (
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
        '<title>Local model evaluation report</title><style>body{font:16px Segoe UI,Arial,sans-serif;max-width:900px;'
        'margin:32px auto;padding:0 20px;color:#182437;line-height:1.55}table{border-collapse:collapse;width:100%}'
        'td,th{padding:7px;border:1px solid #ccd4df;text-align:left}svg{max-width:400px;height:auto}caption{text-align:left}</style>'
        f'<h1>Local model evaluation report</h1><p>Run <code>{escape(str(safe_metadata.get("evaluation_run_id", "not_recorded")))}</code> · '
        f'{escape(str(safe_metadata.get("language", "unknown")))} · {escape(str(safe_metadata.get("validation_scope", "unknown")))}</p>'
        '<p>This cohort report does not establish authorship or university validity.</p>'
        f'<table><caption>Evaluation metrics</caption><thead><tr><th>Split</th><th>Metric</th><th>Value</th></tr></thead><tbody>{html_rows}</tbody></table>'
        f'<h2>Calibration reliability</h2>{chart}<h2>Limitations</h2><ul>{limitation_html}</ul></html>'
    )
    (target / "report.html").write_text(html, encoding="utf-8")
    return {name: str(target / name) for name in ("run.json", "metrics.csv", "reliability.csv", "report.md", "report.html")}
