"""M0.6 - append-only, hash-chained audit log in the real database (FR-13.1, 13.2)."""

from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from conftest import superuser

from app.pg.manager import EmbeddedPostgres
from app.services.audit import AuditLog

UID = "3f2b8c1e-5a54-4d0e-9f43-0a1b2c3d4e5f"


def fill(audit: AuditLog, n: int = 5) -> None:
    for i in range(n):
        audit.append("login_ok", user_id=UID, payload={"n": i})


def test_records_who_where_when_source_and_model(audit: AuditLog, clock) -> None:  # type: ignore[no-untyped-def]
    audit.append(
        "parse_done", user_id=UID, case_id=UID, source_ref=UID, payload={"rows": 3}, model_release_id="m-1.0"
    )
    (r,) = audit.page()
    assert (r.user_id, r.computer_name, r.ts, r.action) == (UID, "PC-TEST", clock.now, "parse_done")
    assert (r.case_id, r.source_ref, r.payload, r.model_release_id) == (UID, UID, {"rows": 3}, "m-1.0")


def test_clean_chain_verifies(audit: AuditLog) -> None:
    assert audit.verify().ok
    fill(audit)
    result = audit.verify()
    assert result.ok
    assert result.rows == 5


@pytest.mark.parametrize("role", ["app_rw", "app_audit", "app_owner", "app_super"])
@pytest.mark.parametrize(
    "statement", ["UPDATE audit_log SET action = 'x'", "DELETE FROM audit_log", "TRUNCATE audit_log"]
)
def test_no_role_can_change_history(audit: AuditLog, pg: EmbeddedPostgres, role: str, statement: str) -> None:
    fill(audit)
    with (
        psycopg.connect(**{**pg.conninfo(role), "dbname": "investigation"}, autocommit=True) as c,
        pytest.raises((psycopg.errors.InsufficientPrivilege, psycopg.errors.RaiseException)),
    ):
        c.execute(statement)
    assert audit.verify().rows == 5


@pytest.mark.parametrize(
    "tamper",
    [
        "UPDATE audit_log SET computer_name = 'OTHER' WHERE seq = (SELECT min(seq) + 2 FROM audit_log)",
        "UPDATE audit_log SET payload = '{\"n\": 9}' WHERE seq = (SELECT min(seq) + 2 FROM audit_log)",
        "DELETE FROM audit_log WHERE seq = (SELECT min(seq) FROM audit_log)",
        "DELETE FROM audit_log WHERE seq = (SELECT min(seq) + 2 FROM audit_log)",
        "DELETE FROM audit_log WHERE seq = (SELECT max(seq) FROM audit_log)",
        "DELETE FROM audit_log",
    ],
)
def test_tampering_with_triggers_off_is_detected(audit: AuditLog, pg: EmbeddedPostgres, tamper: str) -> None:
    fill(audit)
    with superuser(pg) as c:
        c.execute("SET session_replication_role = replica")
        c.execute(tamper)
    assert not audit.verify().ok


def test_new_entries_do_not_hide_an_earlier_cut(audit: AuditLog, pg: EmbeddedPostgres) -> None:
    fill(audit)
    with superuser(pg) as c:
        c.execute("SET session_replication_role = replica")
        c.execute("DELETE FROM audit_log WHERE seq = (SELECT max(seq) FROM audit_log)")
    audit.append("login_ok", user_id=UID)
    assert not audit.verify().ok


def test_parallel_writers_keep_one_chain(audit: AuditLog) -> None:
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda i: audit.append("login_ok", payload={"n": i}), range(40)))
    result = audit.verify()
    assert result.ok
    assert result.rows == 40


def test_case_values_are_refused(audit: AuditLog) -> None:
    with pytest.raises(ValueError, match="payload"):
        audit.append("login_ok", payload={"phone": "6000123456"})
    with pytest.raises(ValueError, match="action"):
        audit.append("called 6000123456")
    with pytest.raises(ValueError, match="source_ref"):
        audit.append("login_ok", source_ref="C:/evidence/6000123456.csv")
    assert audit.page() == []


def test_deleting_the_head_file_does_not_hide_a_cut(audit: AuditLog, pg: EmbeddedPostgres) -> None:
    fill(audit)
    with superuser(pg) as c:
        c.execute("SET session_replication_role = replica")
        c.execute("DELETE FROM audit_log WHERE seq = (SELECT max(seq) FROM audit_log)")
    audit._head_file.unlink()
    fill(audit, 2)  # starting the app and logging in write entries before anyone can check
    assert audit.verify().problem == "head_record_missing"


def test_a_damaged_head_file_is_not_called_a_removal(audit: AuditLog, pg: EmbeddedPostgres) -> None:
    fill(audit)
    audit._head_file.write_bytes(bytes(80))  # what a power cut can leave behind
    assert audit.verify().problem == "head_record_damaged"
    fill(audit, 2)
    assert audit.verify().problem == "head_record_damaged"
    # and a later cut is still found
    with superuser(pg) as c:
        c.execute("SET session_replication_role = replica")
        c.execute("DELETE FROM audit_log WHERE seq = (SELECT max(seq) FROM audit_log)")
    assert audit.verify().problem == "newest_entries_removed"


def test_wiping_the_whole_log_and_the_head_file_is_detected(audit: AuditLog, pg: EmbeddedPostgres) -> None:
    fill(audit)
    with superuser(pg) as c:
        c.execute("SET session_replication_role = replica")
        c.execute("DELETE FROM audit_log")
    audit._head_file.unlink()
    fill(audit, 2)
    assert audit.verify().problem == "head_record_missing"
