"""M0.2, M0.3, M0.7, M0.8 - the real app as its own process: start, network, kill -9, restart, logs."""

import json
import platform
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import httpx
import psutil
import pytest
from conftest import ADMIN, OFFICER, prepared_cluster
from running_app import RunningApp, postgres_of

from app import desktop, runtime
from app.config import ConfigError
from app.pg.lock import InstanceLock

PHONE, ACCOUNT = "6000123456", "501000123456"  # synthetic
START_AND_TRY_TO_GET_OUT = """
import json, socket, sys
from pathlib import Path
from app.runtime import Runtime
r = Runtime(Path(sys.argv[1]))
r.start()
try:
    socket.create_connection(("192.0.2.1", 443), 2)
except OSError as e:
    print(json.dumps([type(e).__name__, r.port, r.launch_token]))
r.stop()
"""

LAN_PROBE = (
    "import socket,sys\n"
    "try: socket.create_connection((sys.argv[1], int(sys.argv[2])), 3).close(); print('open')\n"
    "except OSError: print('refused')"
)


class FakeRuntime:
    stopped = False
    origin = "http://127.0.0.1:1"
    launch_token = "t"

    def __init__(self, root: Path) -> None: ...
    def start(self) -> None: ...
    def stop(self) -> None:
        FakeRuntime.stopped = True


@pytest.fixture(scope="module")
def data(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return prepared_cluster(tmp_path_factory.mktemp("desktop"))


@pytest.fixture(scope="module")
def running(data: Path) -> Iterator[RunningApp]:
    app = RunningApp(data)
    yield app
    if app.process.poll() is None:
        app.close()


def test_api_answers_and_needs_the_launch_token(running: RunningApp) -> None:
    assert running.http.get("/setup").json() == {"needed": True}
    assert httpx.get(f"http://127.0.0.1:{running.port}/api/setup").status_code == 401


def test_whole_process_tree_talks_only_to_this_computer(running: RunningApp) -> None:
    listening, remote = [], []
    for p in running.tree():
        for c in p.net_connections("inet"):
            if c.status == psutil.CONN_LISTEN:
                listening.append(c.laddr.ip)
            elif c.raddr:
                remote.append(c.raddr.ip)
    assert len(listening) >= 2  # the API and PostgreSQL
    assert set(listening) == {"127.0.0.1"}
    assert set(remote) <= {"127.0.0.1"}


def test_not_reachable_through_the_network_address(running: RunningApp) -> None:
    addresses = [
        a.address
        for name in psutil.net_if_addrs().values()
        for a in name
        if a.family.name == "AF_INET" and not a.address.startswith("127.")
    ]
    if not addresses:
        pytest.skip("this computer has no network address")
    # A separate process, because the outbound guard would stop this test from trying.
    out = subprocess.run(
        [sys.executable, "-c", LAN_PROBE, addresses[0], str(running.port)],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert out.stdout.strip() == "refused"


def test_second_copy_is_refused_and_the_first_keeps_running(running: RunningApp, data: Path) -> None:
    second = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.desktop",
            "--headless",
            str(data / "other.json"),
            "--data-dir",
            str(data),
        ],
        timeout=30,
    )
    assert second.returncode == 3
    assert running.http.get("/setup").status_code == 200


def test_kill_and_relaunch_keeps_accounts_and_audit(running: RunningApp, data: Path) -> None:
    http = running.http
    assert http.post("/setup/admin", json={"username": ADMIN[0], "password": ADMIN[1]}).status_code == 201
    session = http.post("/auth/login", json={"username": ADMIN[0], "password": ADMIN[1]}).json()["session"]
    running.kill()

    again = RunningApp(data)
    try:
        assert again.port != 0
        assert again.http.get("/setup").json() == {"needed": False}
        # the old session does not survive the restart
        assert again.http.get("/auth/session", headers={"X-Session": session}).status_code == 401
        r = again.http.post("/auth/login", json={"username": ADMIN[0], "password": ADMIN[1]})
        head = {"X-Session": r.json()["session"]}
        body = {"username": OFFICER[0], "password": OFFICER[1], "role": "io"}
        assert again.http.post("/admin/users", headers=head, json=body).status_code == 201
        # Case values through every kind of path: refused, processed and stored, and an officer's own request.
        chat = f"/cases/{ACCOUNT}/chat"
        assert again.http.post(chat, headers=head, json={"q": PHONE}).status_code == 403
        assert (
            again.http.post("/auth/login", json={"username": PHONE, "password": ACCOUNT}).status_code == 401
        )
        named = {"username": PHONE, "password": "p " + ACCOUNT, "role": "io"}
        assert again.http.post("/admin/users", headers=head, json=named).status_code == 201
        assert again.http.post("/admin/users", headers=head, json=named).status_code == 409
        r = again.http.post("/auth/login", json={"username": PHONE, "password": "p " + ACCOUNT})
        io = {"X-Session": r.json()["session"]}
        assert again.http.post(chat, headers=io, json={"q": PHONE}).status_code == 422
        case = {"crime_no": ACCOUNT, "incident_date": "2026-09-01", "station": PHONE, "district": PHONE}
        case_id = again.http.post("/cases", headers=io, json=case).json()["id"]
        real = f"/cases/{case_id}/chat"
        asked = again.http.post(
            real, headers=io, json={"question": PHONE, "tool": "subscriber", "args": {"number": PHONE}}
        )
        assert asked.json()["meta"]["refused"] is True
        assert again.http.post(real, headers=io, json={"question": PHONE}).status_code == 409
        assert again.http.get("/admin/audit/verify", headers=head).json()["ok"] is True
        entries = again.http.get("/admin/audit", headers=head).json()
        launch_token = again.http.headers["Authorization"].removeprefix("Bearer ")
    finally:
        code = again.close()
    assert code == 0
    assert postgres_of(data) == []
    assert {e["computer_name"] for e in entries} == {platform.node()}

    logs = "".join(f.read_text(encoding="utf-8", errors="replace") for f in (data / "logs").iterdir())
    assert "app_started" in logs
    for private in (
        PHONE,
        ACCOUNT,
        ADMIN[0],
        ADMIN[1],
        OFFICER[0],
        OFFICER[1],
        head["X-Session"],
        launch_token,
    ):
        assert private not in logs


def test_the_running_app_blocks_outbound_and_each_launch_differs(tmp_path: Path) -> None:
    data = prepared_cluster(tmp_path)
    runs = []
    for _ in range(2):
        out = subprocess.run(
            [sys.executable, "-c", START_AND_TRY_TO_GET_OUT, str(data)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        runs.append(json.loads(out.stdout))
    assert [r[0] for r in runs] == ["OutboundBlockedError"] * 2
    assert runs[0][1] != runs[1][1]
    assert runs[0][2] != runs[1][2]


def test_no_window_without_webview2(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """pywebview would silently use Internet Explorer, where none of the offline settings apply."""
    monkeypatch.setattr("webview.platforms.winforms.renderer", "mshtml")
    monkeypatch.setattr("webview.create_window", lambda *a, **k: pytest.fail("opened a window"))
    monkeypatch.setattr(desktop, "Runtime", FakeRuntime)
    told: list[str] = []
    monkeypatch.setattr(desktop, "_tell", lambda message, quiet: told.append(message))
    assert desktop.main(["--data-dir", str(tmp_path)]) == 1
    assert "WebView2" in told[0]
    assert FakeRuntime.stopped


def test_a_bad_config_stops_the_app_before_anything_starts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def bad() -> None:
        raise ConfigError("config/app.yaml: idle_lock_minutes")

    monkeypatch.setattr(runtime, "load_settings", bad)
    code = desktop.main(["--headless", str(tmp_path / "ready.json"), "--data-dir", str(tmp_path / "d")])
    assert code == 1
    assert not (tmp_path / "ready.json").exists()
    assert not (tmp_path / "d" / "pgdata").exists()
    InstanceLock(tmp_path / "d").acquire()  # nothing still holds the folder
