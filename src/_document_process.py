"""Deadline and cancellation support for local document subprocesses."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable, Sequence
from threading import Event, Thread
from time import monotonic

from .operations import check_cancelled
from ._windows_process_limits import DEFAULT_CHILD_MEMORY_LIMIT, limit_windows_child_memory


def run_document_process(
    args: Sequence[str],
    data: bytes,
    timeout: float,
    cancelled: Callable[[], bool] | None = None,
    *,
    max_output: int = 16 * 1024 * 1024,
    memory_limit_bytes: int = DEFAULT_CHILD_MEMORY_LIMIT,
) -> bytes:
    check_cancelled(cancelled)
    deadline = monotonic() + timeout
    with subprocess.Popen(
        args,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    ) as process:
        try:
            job = limit_windows_child_memory(process, memory_limit_bytes)
        except OSError:
            if process.poll() is None:
                process.kill()
            process.wait()
            raise
        stdin, stdout = process.stdin, process.stdout
        assert stdin is not None and stdout is not None
        output = bytearray()
        overflow = Event()

        def write_input() -> None:
            try:
                with stdin:
                    stdin.write(data)
            except OSError:
                pass  # The child may exit before consuming an invalid input.

        def read_output() -> None:
            with stdout:
                while chunk := stdout.read(64 * 1024):
                    if len(output) + len(chunk) > max_output:
                        overflow.set()
                        return
                    output.extend(chunk)

        writer = Thread(target=write_input, daemon=True)
        reader = Thread(target=read_output, daemon=True)
        writer.start()
        reader.start()
        try:
            while process.poll() is None or writer.is_alive() or reader.is_alive():
                check_cancelled(cancelled)
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(args, timeout)
                if overflow.wait(min(remaining, 0.05)):
                    break
            if overflow.is_set():
                raise subprocess.SubprocessError("Document tool output exceeded its limit.")
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()
            writer.join()
            reader.join()
            if job is not None:
                job.close()
        check_cancelled(cancelled)
        if process.returncode:
            raise subprocess.CalledProcessError(process.returncode, args)
        return bytes(output)
