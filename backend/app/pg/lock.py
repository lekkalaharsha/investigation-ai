"""One running copy per data folder, so a second launch cannot stop the first one's database."""

import os
import sys
from pathlib import Path
from typing import IO


class AlreadyRunningError(RuntimeError):
    """Another copy of the app is using this data folder."""


class InstanceLock:
    """An OS file lock: Windows releases it even when the app is killed."""

    def __init__(self, data_root: Path) -> None:
        self._path = data_root / "app.lock"
        self._file: IO[bytes] | None = None

    def acquire(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        f = self._path.open("a+b")
        try:
            f.seek(0)
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            f.close()
            raise AlreadyRunningError("InvestigationAI is already running") from e
        self._file = f

    def release(self) -> None:
        if self._file is None:
            return
        if sys.platform == "win32":
            import msvcrt

            self._file.seek(0, os.SEEK_SET)
            msvcrt.locking(self._file.fileno(), msvcrt.LK_UNLCK, 1)
        self._file.close()
        self._file = None
