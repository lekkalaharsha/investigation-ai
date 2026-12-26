"""M0.2 - the bundled PostgreSQL: first run, secrets file and single instance."""

from pathlib import Path

import psycopg
import pytest

from app.config import pg_bin_dir
from app.pg.lock import AlreadyRunningError, InstanceLock
from app.pg.manager import EmbeddedPostgres
from app.pg.secrets import SecretStore


def connect(pg: EmbeddedPostgres, role: str = "app_owner") -> psycopg.Connection:
    return psycopg.connect(**pg.conninfo(role), autocommit=True)


def test_interrupted_first_run_starts_over(tmp_path: Path) -> None:
    root = tmp_path / "பயனர் பெயர்"  # Tamil letters and a space, like a real Windows user folder
    half = root / "pgdata.init"
    half.mkdir(parents=True)
    (half / "PG_VERSION").write_text("16")
    p = EmbeddedPostgres(root, pg_bin_dir())
    p.start()
    assert p.is_healthy()
    with connect(p) as c:
        assert c.execute("SELECT 1").fetchone() == (1,)
    p.stop()
    assert not p.is_healthy()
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
