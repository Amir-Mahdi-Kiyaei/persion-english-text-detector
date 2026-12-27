"""Cooperative cancellation shared by synchronous services and Qt workers."""

import os
import subprocess
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryFile
from time import monotonic

from ._windows_process_limits import limit_windows_child_memory

Cancellation = Callable[[], bool]


class OperationCancelled(RuntimeError):
    """The caller requested that processing stop."""


def check_cancelled(cancelled: Cancellation | None) -> None:
    if cancelled is not None and cancelled():
        raise OperationCancelled("پردازش لغو شد.")


def run_local_tool(
    command: list[str],
    cwd: Path,
    *,
    timeout: float,
    max_output: int = 512 * 1024,
    cancelled: Cancellation | None = None,
) -> bytes:
    """Collect bounded stdout without inheriting terminal input or exposing stderr."""
    check_cancelled(cancelled)
    with TemporaryFile(dir=cwd) as output:
        with subprocess.Popen(
            command, cwd=cwd, stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ) as child:
            try:
                job = limit_windows_child_memory(child)
            except OSError:
                if child.poll() is None:
                    child.kill()
                child.wait()
                raise
            deadline = monotonic() + timeout
            try:
                while True:
                    check_cancelled(cancelled)
                    if os.fstat(output.fileno()).st_size > max_output:
                        raise ValueError("local tool output limit exceeded")
                    remaining = deadline - monotonic()
                    if remaining <= 0:
                        raise TimeoutError("local tool timed out")
                    try:
                        return_code = child.wait(min(0.1, remaining))
                        break
                    except subprocess.TimeoutExpired:
                        continue
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait()
                if job is not None:
                    job.close()
        output.seek(0)
        data = output.read(max_output + 1)
        if len(data) > max_output or return_code != 0:
            raise ValueError("local tool failed or output exceeded limit")
        return data
