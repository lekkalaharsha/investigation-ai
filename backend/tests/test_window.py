"""M0.2, FR-14.2 - the real window. It opens on the screen for a few seconds."""

import ctypes
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

import psutil
import pytest
from conftest import prepared_cluster
from running_app import kill_all, postgres_of

from app.config import UI_DIR

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(sys.platform != "win32", reason="Windows desktop app"),
    pytest.mark.skipif(not (UI_DIR / "index.html").exists(), reason="run `make ui` first"),
]
WM_CLOSE = 0x10


def find_window(pids: set[int]) -> int | None:
    user32, found = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def check(handle: int, _: int) -> bool:
        pid, title = wintypes.DWORD(), ctypes.create_unicode_buffer(64)
        user32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
        user32.GetWindowTextW(handle, title, 64)
        if pid.value in pids and user32.IsWindowVisible(handle) and title.value == "InvestigationAI":
            found.append(handle)
        return True

    user32.EnumWindows(check, 0)
    return found[0] if found else None


def test_window_opens_stays_on_this_computer_and_closes_cleanly(tmp_path: Path) -> None:
    data = prepared_cluster(tmp_path)
    app = subprocess.Popen([sys.executable, "-m", "app.desktop", "--data-dir", str(data)])
    me = psutil.Process(app.pid)
    log = data / "logs" / "app.log"
    outside: set[tuple[str, str]] = set()
    try:
        ready_at = 0.0
        deadline = time.monotonic() + 45
        # Watch for a while after loading: the browser part of Windows makes its own calls late.
        while not ready_at or time.monotonic() < ready_at + 12:
            assert app.poll() is None, "the app closed by itself"
            assert time.monotonic() < deadline, "the page never loaded"
            family = {p.pid: p.name() for p in [me, *me.children(recursive=True)]}
            for c in psutil.net_connections("inet"):
                if c.pid in family and c.raddr and c.raddr.ip not in ("127.0.0.1", "::1"):
                    outside.add((family[c.pid], c.raddr.ip))
            if not ready_at and log.exists() and "window_loaded" in log.read_text(encoding="utf-8"):
                ready_at = time.monotonic()
            time.sleep(0.05)
        assert outside == set()
        # Outside calls are rare and late, so not seeing one proves little; the switch itself is checked too.
        assert "smartscreen_off" in log.read_text(encoding="utf-8")
        assert "msedgewebview2.exe" in family.values()
        everything = [me, *me.children(recursive=True), *postgres_of(data)]
        window = find_window(set(family))
        assert window
        ctypes.windll.user32.PostMessageW(window, WM_CLOSE, 0, 0)
        assert app.wait(30) == 0
        _, alive = psutil.wait_procs(everything, timeout=10)
        assert alive == []
    finally:
        if app.poll() is None:
            kill_all([*me.children(recursive=True), me, *postgres_of(data)])
