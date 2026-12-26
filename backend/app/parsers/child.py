"""Reads one file in a process of its own, with a memory limit.

A file built to crash a reader or to fill the memory takes down only this process. It gets a path and a
record type on standard input, and returns the result on standard output. No database, no network.
"""

import ctypes
import json
import subprocess
import sys
from ctypes import wintypes
from pathlib import Path
from typing import Any

from app.netguard import block_outbound
from app.parsers.records import parse_file

MEMORY_LIMIT = 2 * 1024**3
TIMEOUT_S = 900
_running: set[subprocess.Popen[bytes]] = set()


class ReaderError(Exception):
    pass


def read_here(request: dict[str, Any]) -> dict[str, Any]:
    saved = [(list(header), dict(columns)) for header, columns in request["saved"]]
    return parse_file(
        Path(request["path"]), request["record_type"], request["mapping"], saved=saved
    ).as_dict()


def reader_command() -> list[str]:
    """How to start the memory-limited reader: the packaged app has a second program for it."""
    if getattr(sys, "frozen", False):
        return [str(Path(sys.executable).with_name("InvestigationAI-reader.exe"))]
    return [sys.executable, "-m", "app.parsers.child"]


def read_in_child(request: dict[str, Any]) -> dict[str, Any]:
    child = subprocess.Popen(  # noqa: S603 - our own program with fixed arguments; the request goes on stdin
        reader_command(),
        cwd=None if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    _running.add(child)
    try:
        out, _ = child.communicate(json.dumps(request).encode(), timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired as e:
        child.kill()
        child.communicate()
        raise ReaderError("timeout") from e
    finally:
        _running.discard(child)
    if child.returncode != 0:
        raise ReaderError("exit")
    result: dict[str, Any] = json.loads(out)
    return result


def stop_children() -> None:
    for child in list(_running):
        child.kill()


class _Limits(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
        ("IoInfo", ctypes.c_uint64 * 6),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


def limit_memory(bytes_allowed: int = MEMORY_LIMIT) -> None:
    """Windows ends an allocation beyond the limit with an error instead of using up the computer."""
    if sys.platform != "win32":
        return
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = kernel.CreateJobObjectW(None, None)
    limits = _Limits(LimitFlags=0x100, ProcessMemoryLimit=bytes_allowed)  # JOB_OBJECT_LIMIT_PROCESS_MEMORY
    if not (
        kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
        and kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess())
    ):
        raise ReaderError("no_memory_limit")


def main() -> int:
    limit_memory()
    block_outbound()
    request = json.loads(sys.stdin.buffer.read())
    sys.stdout.buffer.write(json.dumps(read_here(request)).encode())
    return 0


if __name__ == "__main__":
    sys.exit(main())
