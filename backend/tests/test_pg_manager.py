"""M0.2 - the bundled PostgreSQL: loopback only, passwords, roles and a silent log."""

from collections.abc import Iterator
from pathlib import Path

import psutil
import psycopg
import pytest
from conftest import prepared_cluster

from app.config import pg_bin_dir
from app.pg.manager import EmbeddedPostgres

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


def test_first_run_is_utf8_postgres_16(pg: EmbeddedPostgres) -> None:
    with connect(pg) as c:
        assert c.info.server_version // 10000 == 16
        assert c.execute("SHOW server_encoding").fetchone() == ("UTF8",)
        assert c.execute("SELECT %s::text", ("சென்னை சைபர்",)).fetchone() == ("சென்னை சைபர்",)
        assert c.execute("SELECT upper('é')").fetchone() == ("É",)


def test_listens_on_loopback_only(pg: EmbeddedPostgres) -> None:
    proc = psutil.Process(pg.pid)
    listeners = [c.laddr for c in proc.net_connections("inet") if c.status == psutil.CONN_LISTEN]
    assert [(a.ip, a.port) for a in listeners] == [("127.0.0.1", pg.port)]


def test_password_is_required(pg: EmbeddedPostgres) -> None:
    for role in ("app_super", "app_owner", "app_rw", "app_audit"):
        with pytest.raises(psycopg.OperationalError):
            psycopg.connect(**{**pg.conninfo(role), "password": "wrong"})


def test_runtime_roles_are_not_superusers(pg: EmbeddedPostgres) -> None:
    with connect(pg) as c:
        rows = c.execute(
            "SELECT rolname, rolsuper, rolcreaterole, rolbypassrls FROM pg_roles WHERE rolname LIKE 'app\\_%'"
        ).fetchall()
    flags = {name: any(f) for name, *f in rows}
    assert flags == {"app_super": True, "app_owner": False, "app_rw": False, "app_audit": False}


def test_passwords_are_not_stored_or_passed_in_the_clear(pg: EmbeddedPostgres, root: Path) -> None:
    passwords = [pg.conninfo(r)["password"] for r in ("app_super", "app_owner", "app_rw", "app_audit")]
    assert len(set(passwords)) == 4
    blob = (root / "secrets.bin").read_bytes()
    proc = psutil.Process(pg.pid)
    commands = " ".join(" ".join(p.cmdline()) for p in [proc, *proc.children(recursive=True)])
    for pw in passwords:
        assert pw.encode() not in blob
        assert pw not in commands
    assert not list(root.glob("*pwfile*"))


def test_failed_statements_leave_no_values_in_the_postgres_log(pg: EmbeddedPostgres) -> None:
    with connect(pg) as c:
        c.execute("CREATE TEMP TABLE t (n text UNIQUE)")
        c.execute("INSERT INTO t VALUES (%s)", (PHONE,))
        with pytest.raises(psycopg.errors.UniqueViolation):
            c.execute("INSERT INTO t VALUES (%s)", (PHONE,))
        with pytest.raises(psycopg.errors.InvalidDatetimeFormat):
            c.execute(f"SELECT '{PHONE}x'::date")
    assert PHONE not in pg.log_file.read_text(encoding="utf-8", errors="replace")
