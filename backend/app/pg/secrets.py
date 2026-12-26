"""Generated database passwords, encrypted for the current Windows user (DPAPI)."""

import ctypes
import json
import os
import sys
from pathlib import Path

_NO_UI = 0x1  # CRYPTPROTECT_UI_FORBIDDEN


class _Blob(ctypes.Structure):
    _fields_ = (("size", ctypes.c_uint32), ("data", ctypes.POINTER(ctypes.c_char)))


def _dpapi(name: str, data: bytes) -> bytes:
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    source = _Blob(
        len(data), ctypes.cast(ctypes.create_string_buffer(data, len(data)), ctypes.POINTER(ctypes.c_char))
    )
    result = _Blob()
    if not getattr(crypt32, name)(ctypes.byref(source), None, None, None, None, _NO_UI, ctypes.byref(result)):
        raise OSError("the secrets file cannot be read by this Windows account")
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        kernel32.LocalFree(result.data)


class SecretStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    def exists(self) -> bool:
        return self._path.exists()

    def save(self, values: dict[str, str]) -> None:
        data = json.dumps(values).encode()
        if sys.platform == "win32":
            data = _dpapi("CryptProtectData", data)
        tmp = self._path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        tmp.replace(self._path)

    def load(self) -> dict[str, str]:
        data = self._path.read_bytes()
        if sys.platform == "win32":
            data = _dpapi("CryptUnprotectData", data)
        values: dict[str, str] = json.loads(data)
        return values
