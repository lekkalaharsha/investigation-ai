"""M0.2 - the bundled PostgreSQL: restarts, crashes and lost files."""

import os
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import psutil
import psycopg
import pytest
from conftest import prepared_cluster

from app.config import pg_bin_dir
from app.pg.manager import EmbeddedPostgres, PostgresError

PHONE = "6000123456"


def connect(pg: EmbeddedPostgres, role: str = "app_owner") -> psycopg.Connection:
    return psycopg.connect(**pg.conninfo(role), autocommit=True)


@pytest.fixture(scope="module")
def root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return prepared_cluster(
        tmp_path_factory.mktemp("pg root தமிழ்")
    )  # a space and non-ASCII letters, like a real user folder


@pytest.fixture
def pg(root: Path) -> Iterator[EmbeddedPostgres]:
    p = EmbeddedPostgres(root, pg_bin_dir())
    p.start()
    yield p
    p.stop()


def test_data_survives_a_clean_restart(root: Path) -> None:
    a = EmbeddedPostgres(root, pg_bin_dir())
    a.start()
    with connect(a) as c:
        c.execute("CREATE TABLE keep_clean AS SELECT 1 AS n")
    a.stop()
    assert not psutil.pid_exists(a.pid) or psutil.Process(a.pid).name() != "postgres.exe"
    b = EmbeddedPostgres(root, pg_bin_dir())
    b.start()
    with connect(b) as c:
        assert c.execute("SELECT n FROM keep_clean").fetchone() == (1,)
    b.stop()


def test_recovers_after_postgres_itself_is_killed(root: Path) -> None:
    a = EmbeddedPostgres(root, pg_bin_dir())
    a.start()
    with connect(a) as c:
        c.execute("CREATE TABLE keep_crash AS SELECT 2 AS n")
    proc = psutil.Process(a.pid)
    for p in [proc, *proc.children(recursive=True)]:
        p.kill()
    psutil.wait_procs([proc], timeout=10)
    b = EmbeddedPostgres(root, pg_bin_dir())
    b.start()
    with connect(b) as c:
        assert c.execute("SELECT n FROM keep_crash").fetchone() == (2,)
    b.stop()


def test_reopens_after_the_app_is_killed_and_postgres_left_running(root: Path) -> None:
    code = (
        "import sys,time;from pathlib import Path;from app.config import pg_bin_dir;"
        "from app.pg.manager import EmbeddedPostgres as E;p=E(Path(sys.argv[1]),pg_bin_dir());p.start();"
        "Path(sys.argv[2]).write_text(str(p.pid));time.sleep(600)"
    )
    flag = root / "started.txt"
    app = subprocess.Popen([sys.executable, "-c", code, str(root), str(flag)])
    deadline = time.monotonic() + 60
    while not (flag.exists() and flag.read_text()) and time.monotonic() < deadline:
        time.sleep(0.2)
    left_over = int(flag.read_text())
    # sys.executable in a venv is a launcher, so the real interpreter is its child
    for p in [*psutil.Process(app.pid).children(recursive=True), psutil.Process(app.pid)]:
        if p.is_running() and p.name().lower().startswith("python"):
            p.kill()
    app.wait(10)
    assert psutil.pid_exists(left_over)

    b = EmbeddedPostgres(root, pg_bin_dir())
    b.start()
    assert b.pid != left_over
    assert not psutil.pid_exists(left_over)
    with connect(b) as c:
        assert c.execute("SELECT 1").fetchone() == (1,)
    b.stop()


def test_stale_pid_file_naming_an_unrelated_process(root: Path) -> None:
    (root / "pgdata" / "postmaster.pid").write_text(
        f"{os.getpid()}\n{root / 'pgdata'}\n0\n5432\n\n127.0.0.1\n", encoding="utf-8"
    )
    b = EmbeddedPostgres(root, pg_bin_dir())
    b.start()
    b.stop()


def test_lost_secrets_never_wipe_an_existing_database(root: Path, tmp_path: Path) -> None:
    shutil.move(root / "secrets.bin", tmp_path / "secrets.bin")
    before = (root / "pgdata" / "PG_VERSION").stat().st_mtime_ns
    try:
        with pytest.raises(PostgresError, match="secrets"):
            EmbeddedPostgres(root, pg_bin_dir()).start()
        assert (root / "pgdata" / "PG_VERSION").stat().st_mtime_ns == before
        assert not (root / "secrets.bin").exists()
    finally:
        shutil.move(tmp_path / "secrets.bin", root / "secrets.bin")


def test_a_slow_start_is_waited_for_and_not_started_twice(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After a power cut, recovery can take longer than pg_ctl waits."""
    p = EmbeddedPostgres(root, pg_bin_dir())
    real, starts = p._pg_ctl, []

    def impatient(*args: str) -> int:
        if args[0] != "start":
            return real(*args)
        starts.append(args)
        # the same call, but pg_ctl gives up at once while PostgreSQL goes on starting
        return real(*["0" if a == "60" else a for a in args])

    monkeypatch.setattr(p, "_pg_ctl", impatient)
    p.start()
    try:
        assert p.is_healthy()
        assert len(starts) == 1
        assert psutil.Process(p.pid).name() == "postgres.exe"
    finally:
        p.stop()


def test_a_failed_start_leaves_nothing_running(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    p = EmbeddedPostgres(root, pg_bin_dir())
    pids = []

    def broken() -> None:
        pids.append(p.pid)
        raise psycopg.OperationalError("broken")

    monkeypatch.setattr(p, "_prepare_roles", broken)
    with pytest.raises(psycopg.OperationalError):
        p.start()
    assert pids
    assert not psutil.pid_exists(pids[0])


def test_left_over_server_is_found_after_the_app_moved(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An update can put the programs in another folder; the running server is still ours."""
    a = EmbeddedPostgres(root, pg_bin_dir())
    a.start()
    b = EmbeddedPostgres(root, pg_bin_dir())
    monkeypatch.setattr(b, "_bin", tmp_path)
    try:
        assert b._running()
    finally:
        a.stop()
    assert not b._running()
