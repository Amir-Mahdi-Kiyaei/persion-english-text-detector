"""CPU/runtime benchmark using unlabeled technical fixtures, never training data."""

from __future__ import annotations

import argparse
import json
import os
import platform
from pathlib import Path
import sys
from time import perf_counter, process_time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.analysis_agent import AnalysisAgent


_WORDS = {
    "en": "The method describes a sample, records observations, and compares the measured results with the stated research question.",
    "fa": "این روش نمونه را توصیف می‌کند، مشاهده‌ها را ثبت می‌کند و نتیجه‌ها را با پرسش پژوهش مقایسه می‌کند.",
}


def _rss_bytes() -> int | None:
    try:
        import psutil

        info = psutil.Process().memory_info()
        return int(getattr(info, "peak_wset", info.rss))
    except (ImportError, OSError):
        return None


def benchmark(model_dir: str | Path = "models", iterations: int = 5) -> dict:
    if iterations < 1 or iterations > 100:
        raise ValueError("iterations باید بین ۱ و ۱۰۰ باشد.")
    result = {
        "benchmark_type": "runtime_only_unlabeled_technical_fixtures",
        "model_scope": "frozen_public_baseline",
        "python": platform.python_version(),
        "platform": platform.platform(),
        "processor": platform.processor() or "unknown",
        "logical_cpu_count": os.cpu_count(),
        "gpu": "not_used",
        "iterations": iterations,
        "measurements": {},
        "limitations": [
            "Repeated neutral test strings are used only to measure runtime; they are not labeled or used for model-quality metrics.",
            "Peak RSS is process-wide and may include the Qt/scientific Python runtime; it is not model-only memory.",
        ],
    }
    agent = AnalysisAgent(model_dir=model_dir)
    agent._load_model("en")
    agent._load_model("fa")
    for language in ("fa", "en"):
        result["measurements"][language] = {}
        for band, count in (("short_90_words", 90), ("typical_500_words", 500), ("long_2000_words", 2000)):
            text = " ".join([_WORDS[language]] * ((count // len(_WORDS[language].split())) + 1))
            before_rss = _rss_bytes()
            agent.analyze(text, language_override=language)  # warm up local feature extraction
            wall_start, cpu_start = perf_counter(), process_time()
            for _ in range(iterations):
                agent.analyze(text, language_override=language)
            elapsed = perf_counter() - wall_start
            cpu_elapsed = process_time() - cpu_start
            measured_rss = _rss_bytes()
            result["measurements"][language][band] = {
                "requested_words_approx": count,
                "iterations": iterations,
                "mean_latency_ms": elapsed * 1000 / iterations,
                "documents_per_second": iterations / max(elapsed, 1e-12),
                "cpu_seconds_per_document": cpu_elapsed / iterations,
                "process_peak_rss_bytes_before": before_rss,
                "process_peak_rss_bytes_after": measured_rss,
            }
    return result


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="سنجش محلی زمان و حافظه؛ بدون برچسب‌گذاری یا ارزیابی علمی")
    parser.add_argument("--model-dir", default="models")
    parser.add_argument("--iterations", type=int, default=5)
    parser.add_argument("--output", help="مسیر اختیاری JSON محلی")
    args = parser.parse_args()
    try:
        report = benchmark(args.model_dir, args.iterations)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"سنجش اجرا نشد: {exc}", file=sys.stderr)
        return 2
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        target = Path(args.output)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
