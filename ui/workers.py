"""Workerهای QThread برای جلوگیری از قفل شدن رابط کاربری."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from threading import Event
from time import monotonic

from PyQt5.QtCore import QObject, pyqtSignal, pyqtSlot

from src.analysis_agent import AnalysisAgent
from src.document_reader import DocumentReadError
from src.operations import OperationCancelled, check_cancelled
from src.result_v2 import AnalysisResultV2
from training.train import train_language_model


class OperationWorker(QObject):
    finished = pyqtSignal(object)
    failed = pyqtSignal(str)
    cancelled = pyqtSignal()
    progress = pyqtSignal(str)
    stopped = pyqtSignal()

    def __init__(self, task: Callable, failure_message: str) -> None:
        super().__init__()
        self.task = task
        self.failure_message = failure_message
        self.cancel_request = Event()

    def cancel(self) -> None:
        self.cancel_request.set()

    @pyqtSlot()
    def run(self) -> None:
        try:
            value = self.task(self.progress.emit, self.cancel_request.is_set)
            if self.cancel_request.is_set():
                self.cancelled.emit()
            else:
                self.finished.emit(value)
        except OperationCancelled:
            self.cancelled.emit()
        except DocumentReadError as exc:
            self.failed.emit(str(exc))
        except Exception:
            self.failed.emit(self.failure_message)
        finally:
            self.stopped.emit()


@dataclass(frozen=True)
class BatchUpdate:
    index: int
    state: str
    detail: str = ""
    result: AnalysisResultV2 | None = None
    duration: float = 0.0
    stage: str = ""
    completed_at: str = ""


class BatchWorker(OperationWorker):
    item_changed = pyqtSignal(object)

    def __init__(self, paths: list[tuple[int, str]], analyze_file: Callable) -> None:
        super().__init__(self._process, "پردازش دسته‌ای متوقف شد.")
        self.paths = paths
        self.analyze_file = analyze_file

    def _process(self, progress, cancelled) -> None:
        for index, path in self.paths:
            check_cancelled(cancelled)
            self.item_changed.emit(BatchUpdate(index, "running", stage="extracting"))
            started = monotonic()

            def item_progress(phase: str) -> None:
                progress(phase)
                stage = "extracting" if phase in {"extraction", "preflight", "ocr"} else (
                    "reporting" if phase == "report" else "analyzing"
                )
                self.item_changed.emit(BatchUpdate(index, "running", stage=stage))

            try:
                result = self.analyze_file(path, item_progress, cancelled)
            except OperationCancelled:
                raise
            except DocumentReadError as exc:
                completed_at = datetime.now().astimezone().isoformat(timespec="seconds")
                self.item_changed.emit(BatchUpdate(index, "failed", str(exc), completed_at=completed_at))
            except Exception:
                completed_at = datetime.now().astimezone().isoformat(timespec="seconds")
                self.item_changed.emit(BatchUpdate(index, "failed", "تحلیل این سند انجام نشد.", completed_at=completed_at))
            else:
                completed_at = datetime.now().astimezone().isoformat(timespec="seconds")
                self.item_changed.emit(BatchUpdate(
                    index, "complete", result=result, duration=monotonic() - started, completed_at=completed_at,
                ))


class AnalysisWorker(QObject):
    finished = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, agent: AnalysisAgent, text: str, input_type: str, source_name: str | None, language: str) -> None:
        super().__init__()
        self.agent = agent
        self.text = text
        self.input_type = input_type
        self.source_name = source_name
        self.language = language

    @pyqtSlot()
    def run(self) -> None:
        try:
            result = self.agent.analyze(self.text, self.input_type, self.source_name, self.language)
            self.finished.emit(result)
        except Exception as exc:  # UI پیام قابل فهم نشان می‌دهد.
            self.failed.emit(str(exc))


class TrainingWorker(QObject):
    finished = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, language: str, data_path: str, model_dir: str, calibrated: bool) -> None:
        super().__init__()
        self.language = language
        self.data_path = data_path
        self.model_dir = model_dir
        self.calibrated = calibrated

    @pyqtSlot()
    def run(self) -> None:
        try:
            metadata = train_language_model(self.language, self.data_path, self.model_dir, calibrated=self.calibrated)
            self.finished.emit(metadata)
        except Exception as exc:
            self.failed.emit(str(exc))

