"""M0.2 - the bundled PostgreSQL: first run, secrets file and single instance."""

from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest

from app.config import pg_bin_dir
from app.pg.lock import AlreadyRunningError, InstanceLock
from app.pg.manager import EmbeddedPostgres
from app.pg.secrets import SecretStore

PHONE = "6000123456"


def connect(pg: EmbeddedPostgres, role: str = "app_owner") -> psycopg.Connection:
    return psycopg.connect(**pg.conninfo(role), autocommit=True)


@pytest.fixture(scope="module")
def root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("pg root தமிழ்")  # a space and non-ASCII letters, like a real user folder


@pytest.fixture
def pg(root: Path) -> Iterator[EmbeddedPostgres]:
    p = EmbeddedPostgres(root, pg_bin_dir())
    p.start()
    yield p
    p.stop()


def test_interrupted_first_run_starts_over(tmp_path: Path) -> None:
    half = tmp_path / "pgdata.init"
    half.mkdir()
    (half / "PG_VERSION").write_text("16")
    p = EmbeddedPostgres(tmp_path, pg_bin_dir())
    p.start()
    with connect(p) as c:
        assert c.execute("SELECT 1").fetchone() == (1,)
    p.stop()
    assert not half.exists()


def test_secret_store_round_trip_and_damage(tmp_path: Path) -> None:
    store = SecretStore(tmp_path / "s.bin")
    store.save({"a": "b"})
    assert store.load() == {"a": "b"}
    (tmp_path / "s.bin").write_bytes(b"garbage")
    with pytest.raises(OSError, match="secrets"):
        store.load()


def test_second_instance_is_refused_until_the_first_ends(tmp_path: Path) -> None:
    first = InstanceLock(tmp_path)
    first.acquire()
    with pytest.raises(AlreadyRunningError):
        InstanceLock(tmp_path).acquire()
    first.release()
    second = InstanceLock(tmp_path)
    second.acquire()
    second.release()
