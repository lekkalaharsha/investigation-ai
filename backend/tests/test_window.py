"""M0.2, FR-14.2 - the real window. It opens on the screen for a few seconds."""

import ctypes
import subprocess
import sys
import time
from ctypes import wintypes
from dataclasses import dataclass, field

import psutil
import pytest
from conftest import prepared_cluster
from running_app import kill_all, names_of, postgres_of

from app.config import UI_DIR

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(sys.platform != "win32", reason="Windows desktop app"),
    pytest.mark.skipif(not (UI_DIR / "index.html").exists(), reason="run `make ui` first"),
]
WM_CLOSE = 0x10
BROWSER = "msedgewebview2.exe"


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


@dataclass
class Run:
    """One start and close of the real window."""

    outside: set[tuple[str, str]] = field(default_factory=set)  # (process name, address)
    processes: set[str] = field(default_factory=set)
    log: str = ""
    exit_code: int = -1
    left_running: list[psutil.Process] = field(default_factory=list)


@pytest.fixture(scope="module")
def run(tmp_path_factory: pytest.TempPathFactory) -> Run:
    data = prepared_cluster(tmp_path_factory.mktemp("window"))
    app = subprocess.Popen([sys.executable, "-m", "app.desktop", "--data-dir", str(data)])
    me = psutil.Process(app.pid)
    log = data / "logs" / "app.log"
    result = Run()
    try:
        ready_at = 0.0
        deadline = time.monotonic() + 45
        # Watch for a while after loading: the browser part of Windows makes its own calls late.
        while not ready_at or time.monotonic() < ready_at + 12:
            assert app.poll() is None, "the app closed by itself"
            assert time.monotonic() < deadline, "the page never loaded"
            family = names_of([me, *me.children(recursive=True)])
            result.processes |= set(family.values())
            for c in psutil.net_connections("inet"):
                if c.pid in family and c.raddr and c.raddr.ip not in ("127.0.0.1", "::1"):
                    result.outside.add((family[c.pid], c.raddr.ip))
            if not ready_at and log.exists() and "window_loaded" in log.read_text(encoding="utf-8"):
                ready_at = time.monotonic()
            time.sleep(0.05)
        everything = [me, *me.children(recursive=True), *postgres_of(data)]
        window = find_window(set(family))
        assert window
        ctypes.windll.user32.PostMessageW(window, WM_CLOSE, 0, 0)
        result.exit_code = app.wait(30)
        _, result.left_running = psutil.wait_procs(everything, timeout=10)
    finally:
        if app.poll() is None:
            kill_all([*me.children(recursive=True), me, *postgres_of(data)])
    result.log = log.read_text(encoding="utf-8")
    return result


def test_window_opens_and_closes_cleanly(run: Run) -> None:
    assert "msedgewebview2.exe" in run.processes
    assert (run.exit_code, run.left_running) == (0, [])


def test_the_app_and_its_database_never_connect_outside(run: Run) -> None:
    assert {c for c in run.outside if c[0] != BROWSER} == set()
    assert "smartscreen_off" in run.log


@pytest.mark.xfail(
    strict=False,
    reason="Known: Microsoft's shared WebView2 sometimes connects to Microsoft from its own main process. "
    "No browser setting stops it. Needs a bundled WebView2 with a firewall rule (M9.5).",
)
def test_the_browser_component_never_connects_outside(run: Run) -> None:
    assert {c for c in run.outside if c[0] == BROWSER} == set()
