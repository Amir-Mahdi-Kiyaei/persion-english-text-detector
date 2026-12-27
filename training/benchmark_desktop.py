"""Repeatable, privacy-preserving local desktop-pipeline benchmark."""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import platform
import shutil
import socket
import subprocess
import sys
from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from statistics import median
from tempfile import NamedTemporaryFile, TemporaryDirectory
from time import perf_counter, process_time

from src.analysis_agent import AnalysisAgent
from src.application import AnalysisOptions, AnalysisService
from src.document_reader import read_document
from src.provenance import ProvenanceEngine

SUPPORTED_FIXTURES = {".txt", ".docx", ".pdf"}


def peak_memory_mb() -> float:
    if sys.platform == "win32":
        import ctypes
        from ctypes.wintypes import DWORD, HANDLE

        class ProcessMemory(ctypes.Structure):
            _fields_ = [("size", DWORD), ("faults", DWORD)] + [
                (name, ctypes.c_size_t) for name in
                ("peak", "working", "paged_peak", "paged", "nonpaged_peak", "nonpaged", "pagefile", "pagefile_peak")
            ]

        memory = ProcessMemory()
        memory.size = ctypes.sizeof(memory)
        current_process = ctypes.windll.kernel32.GetCurrentProcess
        current_process.restype = HANDLE
        get_memory = ctypes.windll.psapi.GetProcessMemoryInfo
        get_memory.argtypes = (HANDLE, ctypes.POINTER(ProcessMemory), DWORD)
        if not get_memory(current_process(), ctypes.byref(memory), memory.size):
            raise OSError("could not read process working set")
        return memory.peak / 1024 ** 2
    try:
        import resource
    except ImportError:
        return 0.0
    scale = 1024 ** 2 if sys.platform == "darwin" else 1024
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / scale


def _ram_total_bytes() -> int | None:
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        status = MemoryStatus()
        status.dwLength = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return int(status.ullTotalPhys)
        return None
    try:
        return int(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES"))
    except (AttributeError, OSError, ValueError):
        return None


def _cpu_times() -> tuple[float, float, float, float]:
    values = os.times()
    return values.user, values.system, values.children_user, values.children_system


def _versions() -> dict[str, str | None]:
    result = {}
    for package in ("PyQt5", "pypdf", "python-docx", "scikit-learn", "numpy", "joblib", "hazm"):
        try:
            result[package] = version(package)
        except PackageNotFoundError:
            result[package] = None
    return result


def _environment() -> dict[str, object]:
    try:
        import psutil  # Optional measurement helper; it is not a runtime dependency.

        logical = psutil.cpu_count(logical=True)
        physical = psutil.cpu_count(logical=False)
        available_ram = int(psutil.virtual_memory().available)
    except ImportError:
        logical, physical, available_ram = os.cpu_count(), None, None
    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "os": platform.platform(), "python": platform.python_version(),
        "processor": platform.processor() or None, "physical_cpu_count": physical,
        "logical_cpu_count": logical, "ram_total_bytes": _ram_total_bytes(),
        "ram_available_at_start_bytes": available_ram, "gpu": "not used",
        "disk_class": "not measured", "packages": _versions(),
    }


@contextmanager
def _offline_guard(enabled: bool):
    if not enabled:
        yield
        return
    original_socket, original_create_connection = socket.socket, socket.create_connection

    def denied(*_args, **_kwargs):
        raise RuntimeError("network access is disabled for this benchmark")

    socket.socket = denied
    socket.create_connection = denied
    try:
        yield
    finally:
        socket.socket, socket.create_connection = original_socket, original_create_connection


def _write_unicode_pdf_fixture(path: Path, text: str) -> None:
    from pypdf import PdfWriter
    from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NumberObject, TextStringObject

    writer = PdfWriter()
    page = writer.add_blank_page(595, 842)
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
        NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/CIDFontType2"),
        NameObject("/BaseFont"): NameObject("/SyntheticPersian"),
        NameObject("/CIDSystemInfo"): system_info, NameObject("/DW"): NumberObject(1000),
    })
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type0"),
        NameObject("/BaseFont"): NameObject("/SyntheticPersian"), NameObject("/Encoding"): NameObject("/Identity-H"),
        NameObject("/DescendantFonts"): ArrayObject([writer._add_object(descendant)]),
        NameObject("/ToUnicode"): writer._add_object(unicode_map),
    })
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)}),
    })
    stream = DecodedStreamObject()
    # pypdf's RTL extraction heuristic expects a visual-order run here.
    hex_text = text[::-1].encode("utf-16-be").hex().upper()
    stream.set_data(f"BT /F1 12 Tf 40 810 Td <{hex_text}> Tj ET".encode("ascii"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    writer.write(path)


def create_fixtures(directory: Path) -> list[Path]:
    from docx import Document
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    sentences = (
        "The research team tracked changes in local water measurements after each test. ",
        "پژوهشگران داده‌های محلی را برای بررسی تغییرات در دو دوره ثبت و مقایسه کردند. ",
    )
    fixtures: list[Path] = []
    bodies = {language: [sentence * repetitions for repetitions in (18, 42, 96)]
              for language, sentence in zip(("en", "fa"), sentences)}

    # Put one TXT, DOCX and PDF in each language first so small queue runs
    # include the full format/language matrix. Larger TXT/DOCX fixtures follow.
    for language in ("en", "fa"):
        path = directory / f"benchmark-{language}-small.txt"
        path.write_text(bodies[language][0], encoding="utf-8")
        fixtures.append(path)
    for language in ("en", "fa"):
        path = directory / f"benchmark-{language}-small.docx"
        document = Document()
        document.add_heading("Methods" if language == "en" else "روش پژوهش", level=1)
        document.add_paragraph(bodies[language][0])
        document.save(path)
        fixtures.append(path)

    english_pdf = directory / "benchmark-en.pdf"
    writer = PdfWriter()
    page = writer.add_blank_page(595, 842)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
    stream = DecodedStreamObject()
    body_lines = "\n".join("0 -20 Td (" + sentences[0].strip() + ") Tj" for _ in range(20))
    stream.set_data(f"BT /F1 11 Tf 32 820 Td\n{body_lines}\nET".encode("ascii"))
    page[NameObject("/Contents")] = stream
    writer.write(english_pdf)
    persian_pdf = directory / "benchmark-fa.pdf"
    _write_unicode_pdf_fixture(persian_pdf, sentences[1] * 20)
    fixtures.extend((english_pdf, persian_pdf))

    for language in ("en", "fa"):
        for size, body in zip(("medium", "large"), bodies[language][1:]):
            path = directory / f"benchmark-{language}-{size}.txt"
            path.write_text(body, encoding="utf-8")
            fixtures.append(path)
    for language in ("en", "fa"):
        for size, body in zip(("medium", "large"), bodies[language][1:]):
            path = directory / f"benchmark-{language}-{size}.docx"
            document = Document()
            document.add_heading("Methods" if language == "en" else "روش پژوهش", level=1)
            document.add_paragraph(body)
            document.save(path)
            fixtures.append(path)
    return fixtures


def _fixtures_from_directory(directory: str | Path) -> list[Path]:
    root = Path(directory).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError("fixture path must be a directory")
    fixtures = []
    for path in sorted(root.iterdir(), key=lambda item: item.name.casefold()):
        if path.is_symlink():
            raise ValueError("symlink fixtures are not allowed")
        if path.is_file() and path.suffix.casefold() in SUPPORTED_FIXTURES:
            if path.resolve(strict=True).parent != root:
                raise ValueError("fixtures must be direct children of the selected directory")
            fixtures.append(path)
    if not fixtures:
        raise ValueError("fixture directory has no supported TXT, DOCX or PDF files")
    return fixtures


def _percentile(values: list[float], percentile: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(percentile * len(ordered)) - 1)] if ordered else 0.0


def _phase_summary(records: list[dict[str, object]], phase: str) -> dict[str, float]:
    values = [float(row[phase]) * 1000 for row in records]
    return {"p50_ms": round(median(values), 2), "p95_ms": round(_percentile(values, 0.95), 2)} if values else {}


def _directory_size(directory: Path) -> int:
    return sum(path.stat().st_size for path in directory.rglob("*") if path.is_file())


def run(
    count: int,
    model_dir: str | None = None,
    *,
    fixture_dir: str | Path | None = None,
    offline: bool = False,
    queue_size: int | None = None,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    if count < 1 or count > 100_000:
        raise ValueError("count must be between 1 and 100,000")
    with TemporaryDirectory(prefix="academic-pipeline-benchmark-") as temporary:
        work = Path(temporary)
        if fixture_dir is None:
            fixtures = create_fixtures(work)
            origin = "generated_synthetic_non_sensitive"
        else:
            fixtures = _fixtures_from_directory(fixture_dir)
            origin = "user_configured_local_fixtures"

        setup_started = perf_counter()
        service = AnalysisService(AnalysisAgent(model_dir=model_dir), provenance=ProvenanceEngine(enable_c2pa=False))
        setup_seconds = perf_counter() - setup_started
        cpu_before = _cpu_times()
        process_cpu_before = process_time()
        enqueued_at = perf_counter()
        processing_started = enqueued_at
        records: list[dict[str, object]] = []
        formats: Counter[str] = Counter()
        outcomes: Counter[str] = Counter()
        temporary_peak_bytes = _directory_size(work)

        for index in range(count):
            source = fixtures[index % len(fixtures)]
            queue_started = perf_counter()
            before = queue_started
            document = read_document(source)
            extracted = perf_counter()
            result = service.analyze_document(document, options=AnalysisOptions())
            completed = perf_counter()
            row = {
                "queue_size": queue_size or count, "position": index + 1,
                "fixture_id": f"fixture-{index + 1:04d}", "fixture_origin": origin,
                "format": document.input_type, "language": document.language,
                "word_count": document.word_count, "extraction_seconds": extracted - before,
                "analysis_seconds": completed - extracted, "total_seconds": completed - before,
                "queue_wait_seconds": queue_started - enqueued_at,
                "status": result.detection_result.status,
            }
            records.append(row)
            formats[document.input_type] += 1
            outcomes[result.detection_result.status] += 1
            temporary_peak_bytes = max(temporary_peak_bytes, _directory_size(work))

        elapsed = perf_counter() - processing_started
        cpu_after = _cpu_times()
        process_cpu_after = process_time()
        runs_by_format: dict[str, dict[str, object]] = {}
        for file_format in sorted(formats):
            subset = [row for row in records if row["format"] == file_format]
            runs_by_format[file_format] = {
                "count": len(subset), "extraction": _phase_summary(subset, "extraction_seconds"),
                "analysis": _phase_summary(subset, "analysis_seconds"),
                "total": _phase_summary(subset, "total_seconds"),
            }
        runs_by_format_language: dict[str, dict[str, object]] = {}
        for file_format, language in sorted({(str(row["format"]), str(row["language"])) for row in records}):
            subset = [row for row in records if row["format"] == file_format and row["language"] == language]
            runs_by_format_language[f"{file_format}/{language}"] = {
                "count": len(subset), "extraction": _phase_summary(subset, "extraction_seconds"),
                "analysis": _phase_summary(subset, "analysis_seconds"),
                "total": _phase_summary(subset, "total_seconds"),
            }
        report = {
            "schema_version": "1.0", "fixture_origin": origin,
            "count": count, "queue_worker_count": 1,
            "queue_semantics": "All items are considered enqueued at batch start and processed sequentially by one worker; queue wait excludes Qt scheduling overhead.",
            "formats": dict(formats), "format_latency": runs_by_format,
            "format_language_latency": runs_by_format_language,
            "detection_status_counts": dict(outcomes),
            "elapsed_seconds": round(elapsed, 3),
            "documents_per_second": round(count / elapsed, 3) if elapsed else None,
            "documents_per_hour": round(count / elapsed * 3600, 1) if elapsed else None,
            "setup_seconds": round(setup_seconds, 4),
            "first_document": records[0] if records else None,
            "repeat_documents": {
                "count": max(0, len(records) - 1),
                "extraction": _phase_summary(records[1:], "extraction_seconds"),
                "analysis": _phase_summary(records[1:], "analysis_seconds"),
                "total": _phase_summary(records[1:], "total_seconds"),
            },
            "queue_wait": {
                "p50_ms": round(median([float(row["queue_wait_seconds"]) * 1000 for row in records]), 2),
                "p95_ms": round(_percentile([float(row["queue_wait_seconds"]) * 1000 for row in records], 0.95), 2),
                "last_item_ms": round(float(records[-1]["queue_wait_seconds"]) * 1000, 2),
            },
            "process_cpu_seconds": round(process_cpu_after - process_cpu_before, 3),
            "os_cpu_seconds": {
                "parent": round((cpu_after[0] + cpu_after[1]) - (cpu_before[0] + cpu_before[1]), 3),
                "child_processes": round((cpu_after[2] + cpu_after[3]) - (cpu_before[2] + cpu_before[3]), 3),
            },
            "peak_parent_process_memory_mib": round(peak_memory_mb(), 2),
            "benchmark_fixture_directory_peak_bytes": temporary_peak_bytes,
            "temporary_files_created_by_reader": 0,
            "offline_socket_guard": offline,
        }
        return report, records


def _measure_gui_startup(offline: bool) -> dict[str, object]:
    probe = r'''import asyncio, json, os, socket, ssl, sys, time
def denied(*args, **kwargs):
    raise RuntimeError("network disabled")
socket.socket = denied
socket.create_connection = denied
sys.path.insert(0, sys.argv[1])
started = time.perf_counter()
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtCore import QSettings
from PyQt5.QtWidgets import QApplication
from ui.main_window import MainWindow
app = QApplication([])
app_started = time.perf_counter()
temporary = sys.argv[2]
windows = []
for index in range(4):
    begin = time.perf_counter()
    window = MainWindow(preferences=QSettings(os.path.join(temporary, f"prefs-{index}.ini"), QSettings.IniFormat),
                        history_path=os.path.join(temporary, f"history-{index}.sqlite3"))
    window.show()
    app.processEvents()
    windows.append((window, time.perf_counter() - begin))
    window.close()
    app.processEvents()
print(json.dumps({"process_to_qapplication_ms": (app_started - started) * 1000,
                  "window_open_close_ms": [duration * 1000 for _, duration in windows]}))
'''
    with TemporaryDirectory(prefix="article-ui-startup-") as temporary:
        environment = os.environ.copy()
        environment["QT_QPA_PLATFORM"] = "offscreen"
        if os.name == "nt" and environment.get("WINDIR"):
            environment["QT_QPA_FONTDIR"] = str(Path(environment["WINDIR"]) / "Fonts")
        started = perf_counter()
        try:
            completed = subprocess.run(
                [sys.executable, "-I", "-c", probe, str(Path(__file__).resolve().parents[1]), temporary],
                capture_output=True, text=True, timeout=60, check=True, env=environment,
            )
            process_elapsed = perf_counter() - started
            child_result = json.loads(completed.stdout.strip().splitlines()[-1])
        except subprocess.CalledProcessError as exc:
            detail = (exc.stderr or "").strip().replace("\r", " ").replace("\n", " ")[-600:]
            return {
                "status": "unavailable", "reason": f"CalledProcessError exit={exc.returncode}",
                "diagnostic": detail or None, "offline_requested": offline,
            }
        except (OSError, subprocess.SubprocessError, json.JSONDecodeError, IndexError) as exc:
            return {"status": "unavailable", "reason": type(exc).__name__, "offline_requested": offline}
    window_times = child_result["window_open_close_ms"]
    return {
        "status": "measured", "cold_process_to_ready_ms": round(process_elapsed * 1000, 2),
        "process_to_qapplication_ms": round(child_result["process_to_qapplication_ms"], 2),
        "first_window_open_close_ms": round(window_times[0], 2),
        "warm_window_open_close_p50_ms": round(median(window_times[1:]), 2),
        "warm_window_open_close_p95_ms": round(_percentile(window_times[1:], 0.95), 2),
        "mode": "Qt offscreen synthetic startup probe; not a physical display/DPI test",
    }


def _write_atomic(path: str | Path, content: str) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", newline="", dir=destination.parent,
                            prefix=".benchmark-", delete=False) as temporary:
        staged = Path(temporary.name)
        temporary.write(content)
    try:
        os.replace(staged, destination)
    finally:
        staged.unlink(missing_ok=True)


def _queue_sizes(value: str) -> list[int]:
    try:
        sizes = [int(part.strip()) for part in value.split(",") if part.strip()]
    except ValueError as exc:
        raise argparse.ArgumentTypeError("queue sizes must be comma-separated integers") from exc
    if not sizes or any(size < 1 or size > 100_000 for size in sizes):
        raise argparse.ArgumentTypeError("queue sizes must be between 1 and 100,000")
    return sizes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, help="run one queue size; default: --queue-sizes")
    parser.add_argument("--queue-sizes", type=_queue_sizes, default=[1, 3, 5, 10])
    parser.add_argument("--fixture-dir", help="optional local fixture folder with top-level TXT/DOCX/PDF files")
    parser.add_argument("--model-dir", help="model directory; baseline hashes are still enforced")
    parser.add_argument("--output-json", help="write the summary JSON to this path")
    parser.add_argument("--output-csv", help="write per-document timing rows to this path")
    parser.add_argument("--offline", action="store_true", help="deny Python socket creation during benchmark and startup probe")
    parser.add_argument("--skip-gui-startup", action="store_true", help="skip the separate Qt offscreen startup probe")
    parser.add_argument("--startup-only", action="store_true", help="measure Qt startup without loading detector models")
    arguments = parser.parse_args()

    if arguments.startup_only and arguments.skip_gui_startup:
        parser.error("--startup-only cannot be combined with --skip-gui-startup")
    sizes = [] if arguments.startup_only else (
        [arguments.count] if arguments.count is not None else arguments.queue_sizes
    )
    summaries, raw_records = [], []
    try:
        with _offline_guard(arguments.offline):
            for run_index, size in enumerate(sizes):
                summary, rows = run(
                    size, arguments.model_dir, fixture_dir=arguments.fixture_dir,
                    offline=arguments.offline, queue_size=size,
                )
                summary["model_cache_state"] = "cold" if run_index == 0 else "warm_shared_process"
                summaries.append(summary)
                raw_records.extend(rows)
            startup = None if arguments.skip_gui_startup else _measure_gui_startup(arguments.offline)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"سنجش اجرا نشد: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(2) from None

    report = {
        "schema_version": "1.0", "tool": "training.benchmark_desktop",
        "environment": _environment(), "offline": arguments.offline,
        "gui_startup": startup, "runs": summaries,
        "limitations": [
            "Synthetic fixture results measure engineering latency only, not scientific classification quality.",
            "One serial worker is modeled; no parallel analysis concurrency is supported by the current UI queue.",
            "Peak RSS covers this parent process. Windows PDF-child peak RSS and OS-level disk-write peaks are not sampled.",
            "OCR and C2PA are disabled in the benchmark. Qt startup uses the offscreen platform.",
        ],
    }
    rendered = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
    if arguments.output_json:
        _write_atomic(arguments.output_json, rendered + "\n")
    if arguments.output_csv:
        from io import StringIO

        stream = StringIO(newline="")
        fields = ["queue_size", "position", "fixture_id", "fixture_origin", "format", "language", "word_count",
                  "extraction_seconds", "analysis_seconds", "total_seconds", "queue_wait_seconds", "status"]
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(raw_records)
        _write_atomic(arguments.output_csv, stream.getvalue())
    print(rendered)


if __name__ == "__main__":
    main()
