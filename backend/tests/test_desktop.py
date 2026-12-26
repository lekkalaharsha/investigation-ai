"""M0.2, M0.3, M0.7, M0.8 - the real app as its own process: start, network, kill -9, restart, logs."""

import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import httpx
import psutil
import pytest
from conftest import ADMIN, OFFICER, prepared_cluster
from running_app import RunningApp, postgres_of

LAN_PROBE = (
    "import socket,sys\n"
    "try: socket.create_connection((sys.argv[1], int(sys.argv[2])), 3).close(); print('open')\n"
    "except OSError: print('refused')"
)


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
        assert (
            again.http.post("/cases/6000123456/chat", headers=head, json={"q": "6000123456"}).status_code
            == 403
        )
        assert again.http.get("/admin/audit/verify", headers=head).json()["ok"] is True
        launch_token = again.http.headers["Authorization"].removeprefix("Bearer ")
    finally:
        code = again.close()
    assert code == 0
    assert postgres_of(data) == []

    logs = "".join(f.read_text(encoding="utf-8", errors="replace") for f in (data / "logs").iterdir())
    assert "app_started" in logs
    for private in (
        "6000123456",
        ADMIN[0],
        ADMIN[1],
        OFFICER[0],
        OFFICER[1],
        head["X-Session"],
        launch_token,
    ):
        assert private not in logs
