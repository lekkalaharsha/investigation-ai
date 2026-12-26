"""Reads an evidence folder without ever changing it (FR-3.1, 4.1, 4.2).

Files are opened only with mode "rb". Nothing here creates, renames, writes or deletes.
"""

import ctypes
import hashlib
import os
import re
import stat
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.core.errors import AppError
from app.core.record_type import RecordType
from app.logging_setup import get_logger
from app.parsers.classify import classify

MAX_FILES = 5000
_CHUNK = 1024 * 1024
_REMOTE_DRIVE = 4
_LINK_TAGS = {0xA000000C, 0xA0000003}  # symbolic link, junction
_ONLINE_ONLY = 0x1000 | 0x40000 | 0x400000  # offline, recall on open, recall on data access
log = get_logger()


@dataclass(frozen=True)
class Found:
    rel_path: str
    size: int
    mtime: datetime
    sha256: str | None  # of the raw bytes, taken before anything else looks at them
    kind: str
    record_type: RecordType
    status: str
    reason: str | None


def long_path(path: Path) -> str:
    """Windows refuses paths over 260 characters unless they are written this way."""
    return f"\\\\?\\{path}" if sys.platform == "win32" else str(path)


def _is_network(path: str) -> bool:
    if path.startswith(("\\\\", "//", "\\/", "/\\")):
        return True
    if sys.platform != "win32" or not re.match(r"[A-Za-z]:", path):
        return False
    return bool(ctypes.windll.kernel32.GetDriveTypeW(path[:2] + "\\") == _REMOTE_DRIVE)


def folder_problem(path: str, app_folder: Path) -> str | None:
    """Why this folder cannot be used, or None. A network path is refused before anything touches it."""
    if _is_network(path):
        return "folder_not_local"
    folder = Path(path)
    if not folder.is_absolute():
        return "folder_not_found"
    for part in [*reversed(folder.parents), folder]:
        # lstat looks at a link itself. Following one could lead to a network share.
        try:
            if _is_link(os.lstat(part)):
                return "folder_is_link"
        except OSError:
            return "folder_not_found"
    if not folder.is_dir():
        return "folder_not_found"
    folder = folder.resolve()
    if _is_network(str(folder)):
        return "folder_not_local"
    if overlaps(folder, app_folder.resolve()):
        return "folder_overlaps_app"
    return None


def sha256_of(folder: Path, rel_path: str) -> str | None:
    """None when the file is not there or cannot be read."""
    try:
        with open(long_path(folder.joinpath(*rel_path.split("/"))), "rb") as f:
            return hashlib.file_digest(f, "sha256").hexdigest()
    except OSError:
        return None


def _is_link(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) in _LINK_TAGS


def overlaps(a: Path, b: Path) -> bool:
    return a == b or a in b.parents or b in a.parents


def scan_folder(folder: Path, exclude: Iterable[Path] = ()) -> Iterator[Found]:
    """Every file below `folder`, in a fixed order. A file that cannot be read is reported, not skipped."""
    folder = folder.resolve()
    skip = {os.path.normcase(long_path(p.resolve())) for p in exclude}
    entries = list(_walk(long_path(folder), "", skip))
    if len(entries) > MAX_FILES:
        raise AppError(422, "too_many_files")
    for path, rel_path, problem in sorted(entries, key=lambda e: e[1]):
        yield _problem(path, rel_path, *problem) if problem else _read(path, rel_path)


def _walk(folder: str, prefix: str, skip: set[str]) -> Iterator[tuple[str, str, tuple[str, str] | None]]:
    try:
        entries = list(os.scandir(folder))
    except OSError:
        yield folder, prefix or ".", ("unreadable", "in_use_or_no_permission")
        return
    for e in entries:
        if os.path.normcase(e.path) in skip:
            continue
        rel_path = prefix + e.name
        try:
            info = e.stat(follow_symlinks=False)
            is_link = _is_link(info)
            is_folder = e.is_dir(follow_symlinks=False)
        except OSError:
            yield e.path, rel_path, ("unreadable", "in_use_or_no_permission")
            continue
        if is_link:
            yield e.path, rel_path, ("unsupported", "link_not_followed")
        elif is_folder:
            yield from _walk(e.path, rel_path + "/", skip)
        elif getattr(info, "st_file_attributes", 0) & _ONLINE_ONLY:
            # Reading it would make Windows download it.
            yield e.path, rel_path, ("unreadable", "online_only")
        else:
            yield e.path, rel_path, None


def _problem(path: str, rel_path: str, status: str, reason: str) -> Found:
    try:
        info = os.stat(path, follow_symlinks=False)
        size, mtime = info.st_size, info.st_mtime
    except OSError:
        size, mtime = 0, 0.0
    return Found(
        rel_path, size, datetime.fromtimestamp(mtime, UTC), None, "unsupported", "unknown", status, reason
    )


def _read(path: str, rel_path: str) -> Found:
    try:
        with open(path, "rb") as f:
            before = os.fstat(f.fileno())
            digest = hashlib.sha256()
            size = 0
            while chunk := f.read(_CHUNK):
                digest.update(chunk)
                size += len(chunk)
            mtime = datetime.fromtimestamp(before.st_mtime, UTC)
            try:
                c = classify(f)
                result = (c.kind, c.record_type, c.status, c.reason)
            except Exception:  # one bad file never stops the rest (FR-3.5)
                log.exception("classify_failed")
                result = ("unsupported", "unknown", "unreadable", "damaged_file")
            return Found(rel_path, size, mtime, digest.hexdigest(), *result)
    except OSError:
        return _problem(path, rel_path, "unreadable", "in_use_or_no_permission")
