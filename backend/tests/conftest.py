"""Shared fixtures. Every test runs with outbound connections blocked (M0.7)."""

import hashlib
import shutil
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.api.app import create_app
from app.config import load_settings, pg_bin_dir
from app.db import Database
from app.netguard import block_outbound
from app.pg.lock import AlreadyRunningError, InstanceLock
from app.pg.manager import EmbeddedPostgres
from app.services.audit import AuditLog
from app.services.auth import AuthService
from app.services.cases import CaseService
from app.services.chat import ChatService
from app.services.documents import DocumentService
from app.services.imports import ImportService, read_here

block_outbound()

BACKEND = Path(__file__).resolve().parents[1]
PORT = 48123
LAUNCH_TOKEN = "launch-token-for-tests"
ADMIN = ("admin.one", "a long admin phrase")
OFFICER = ("officer.one", "a long officer phrase")


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 28, 9, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kw: float) -> None:
        self.now += timedelta(**kw)


def prepared_cluster(target: Path) -> Path:
    """Copy a ready-made data folder; creating one takes ~9 s. test_pg_first_run.py tests the real thing.

    The copy is rebuilt when PostgreSQL or app/pg changes.
    """
    sources = [*sorted((BACKEND / "app" / "pg").glob("*.py")), pg_bin_dir() / "postgres.exe"]
    key = hashlib.sha256(b"".join(f.read_bytes() for f in sources)).hexdigest()[:16]
    cache = BACKEND / ".pytest_cache" / f"pg-{key}"
    cache.parent.mkdir(exist_ok=True)
    lock = InstanceLock(cache.parent)
    for _ in range(300):
        try:
            lock.acquire()
            break
        except AlreadyRunningError:
            time.sleep(0.2)
    try:
        if not (cache / "ready").exists():
            shutil.rmtree(cache, ignore_errors=True)
            server = EmbeddedPostgres(cache, pg_bin_dir())
            server.start()
            server.stop()
            (cache / "ready").touch()
    finally:
        lock.release()
    shutil.copytree(cache, target, dirs_exist_ok=True)
    return target


@pytest.fixture(scope="session")
def pg(tmp_path_factory: pytest.TempPathFactory) -> Iterator[EmbeddedPostgres]:
    server = EmbeddedPostgres(prepared_cluster(tmp_path_factory.mktemp("cluster")), pg_bin_dir())
    server.start()
    yield server
    server.stop()


@pytest.fixture(scope="session")
def migrated(pg: EmbeddedPostgres) -> Iterator[Database]:
    database = Database(pg)
    database.migrate()
    yield database
    database.close()


@pytest.fixture
def db(migrated: Database, pg: EmbeddedPostgres) -> Database:
    """An empty database. Only a superuser with triggers switched off can empty the audit log."""
    with superuser(pg) as c:
        c.execute("SET session_replication_role = replica")
        c.execute(
            "TRUNCATE audit_log, sessions, users, cases, files, jobs, layouts, import_runs, rejected_rows, chat_messages, templates, documents,"
            " cdr_records, ipdr_sessions, caf_subscribers, bank_transactions, other_documents, entity_index"
        )
        c.execute("ALTER SEQUENCE audit_log_seq RESTART")
    return migrated


def superuser(pg: EmbeddedPostgres) -> psycopg.Connection[Any]:
    return psycopg.connect(**{**pg.conninfo("app_super"), "dbname": "investigation"}, autocommit=True)


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def audit(db: Database, clock: Clock, tmp_path: Path) -> AuditLog:
    return AuditLog(db.audit, head_file=tmp_path / "audit_head.json", computer_name="PC-TEST", clock=clock)


@pytest.fixture
def make_importer(db: Database, audit: AuditLog, tmp_path: Path) -> Callable[..., ImportService]:
    def make(read: Callable[[dict[str, Any]], dict[str, Any]] = read_here) -> ImportService:
        return ImportService(db.app, audit, tmp_path / "app data", read=read)

    return make


@pytest.fixture
def importer(make_importer: Callable[..., ImportService]) -> ImportService:
    return make_importer()


@pytest.fixture
def client(db: Database, audit: AuditLog, clock: Clock, tmp_path: Path) -> TestClient:
    settings = load_settings()
    auth = AuthService(db.app, audit, settings.app, clock=clock)
    cases = CaseService(db.app, audit, tmp_path / "app data", clock=clock)
    imports = ImportService(db.app, audit, tmp_path / "app data", clock=clock)
    rules = settings.analysis
    chat = ChatService(db.app, audit, cases, rules, clock=clock)
    documents = DocumentService(db.app, audit, cases, rules, tmp_path / "app data" / "documents", clock=clock)
    app = create_app(
        auth=auth, audit=audit, cases=cases, imports=imports, chat=chat, documents=documents, engine=db.app,
        port=PORT, launch_token=LAUNCH_TOKEN,
    )  # fmt: skip
    return TestClient(
        app,
        base_url=f"http://127.0.0.1:{PORT}",
        client=("127.0.0.1", 50000),
        headers={"Authorization": f"Bearer {LAUNCH_TOKEN}"},
        raise_server_exceptions=False,
    )


@pytest.fixture
def admin(client: TestClient) -> dict[str, str]:
    """Session header of the first admin."""
    r = client.post("/api/setup/admin", json={"username": ADMIN[0], "password": ADMIN[1]})
    assert r.status_code == 201, r.text
    return login(client, *ADMIN)


@pytest.fixture
def officer(client: TestClient, admin: dict[str, str]) -> dict[str, str]:
    r = client.post(
        "/api/admin/users", headers=admin, json={"username": OFFICER[0], "password": OFFICER[1], "role": "io"}
    )
    assert r.status_code == 201, r.text
    return login(client, *OFFICER)


def login(client: TestClient, username: str, password: str) -> dict[str, str]:
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"X-Session": r.json()["session"]}
