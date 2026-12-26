"""Writes and checks the audit log (FR-13)."""

import json
import os
import re
import threading
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, text

from app.core.audit_chain import GENESIS, AuditRecord, check_payload, find_break, seal
from app.logging_setup import get_logger

_LOCK_KEY = 7_201_300  # one writer at a time across all connections
_ACTION = re.compile(r"[a-z][a-z_]{2,40}")
_UUID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_COLUMNS = (
    "seq, ts, user_id::text, computer_name, action, case_id::text, source_ref, payload, model_release_id, "
    "prev_hash, hash"
)
log = get_logger()


@dataclass(frozen=True)
class VerifyResult:
    ok: bool
    rows: int
    problem: str | None = None


class AuditLog:
    def __init__(
        self,
        engine: Engine,
        *,
        head_file: Path,
        computer_name: str,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._engine = engine
        self._head_file = head_file
        self._computer = computer_name
        self._clock = clock
        self._head_lock = threading.Lock()

    def append(
        self,
        action: str,
        *,
        user_id: str | None = None,
        case_id: str | None = None,
        source_ref: str | None = None,
        payload: Mapping[str, Any] | None = None,
        model_release_id: str | None = None,
    ) -> AuditRecord:
        """Commit one entry. source_ref is a file or document id, never a path or a value."""
        payload = dict(payload or {})
        check_payload(payload)
        if not _ACTION.fullmatch(action):
            raise ValueError("audit action must be a fixed name")
        if source_ref is not None and not _UUID.fullmatch(source_ref):
            raise ValueError("audit source_ref must be an id")
        with self._head_lock:
            with self._engine.begin() as c:
                c.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _LOCK_KEY})
                last = c.execute(text("SELECT hash FROM audit_log ORDER BY seq DESC LIMIT 1")).scalar()
                record = seal(
                    AuditRecord(
                        seq=c.execute(text("SELECT nextval('audit_log_seq')")).scalar_one(),
                        ts=self._clock(),
                        user_id=user_id,
                        computer_name=self._computer,
                        action=action,
                        case_id=case_id,
                        source_ref=source_ref,
                        payload=payload,
                        model_release_id=model_release_id,
                        prev_hash=last or GENESIS,
                        hash="",
                    )
                )
                c.execute(
                    text(
                        "INSERT INTO audit_log VALUES (:seq, :ts, CAST(:user_id AS uuid), :computer_name,"
                        " :action, CAST(:case_id AS uuid), :source_ref, CAST(:payload AS jsonb),"
                        " :model_release_id, :prev_hash, :hash)"
                    ),
                    {**record.__dict__, "payload": json.dumps(payload)},
                )
            self._remember_head(record, last)
        return record

    def page(self, limit: int = 200, before: int | None = None) -> list[AuditRecord]:
        """Newest first."""
        newest = "WHERE seq < :before ORDER BY seq DESC LIMIT :limit"
        sql = f"SELECT {_COLUMNS} FROM audit_log {newest}"  # noqa: S608 - constant text
        with self._engine.connect() as c:
            rows = c.execute(text(sql), {"before": before or 2**62, "limit": limit})
            return [AuditRecord(*r) for r in rows]

    def of_case(self, case_id: str, limit: int = 500) -> list[AuditRecord]:
        """Newest first."""
        sql = f"SELECT {_COLUMNS} FROM audit_log WHERE case_id = CAST(:c AS uuid) ORDER BY seq DESC LIMIT :n"  # noqa: S608
        with self._engine.connect() as c:
            return [AuditRecord(*r) for r in c.execute(text(sql), {"c": case_id, "n": limit})]

    def oldest_first(self) -> Iterator[AuditRecord]:
        sql = f"SELECT {_COLUMNS} FROM audit_log ORDER BY seq"  # noqa: S608 - constant column list
        with self._engine.connect().execution_options(yield_per=1000) as c:
            for r in c.execute(text(sql)):
                yield AuditRecord(*r)

    def verify(self) -> VerifyResult:
        """Recompute every hash, and check that the newest entry we remember writing is still there."""
        rows = 0
        head, problem = self._read_head()
        head_found = head is None

        def counted() -> Iterator[AuditRecord]:
            nonlocal rows, head_found
            for r in self.oldest_first():
                rows += 1
                head_found = head_found or r.hash == head
                yield r

        if find_break(counted()) is not None:
            return VerifyResult(False, rows, "entry_changed_or_removed")
        if not head_found:
            return VerifyResult(False, rows, "newest_entries_removed")
        if problem and rows:
            return VerifyResult(False, rows, problem)
        return VerifyResult(True, rows)

    # The chain cannot show that its last entries were cut off, so the newest hash is also kept in a file.
    # If that file is ever lost or damaged, the new one says so from then on, as a cut cannot be ruled out.

    def _read_head(self) -> tuple[str | None, str | None]:
        """(newest hash, problem)"""
        try:
            head = json.loads(self._head_file.read_text(encoding="ascii"))
            return str(head["hash"]), head["problem"]
        except FileNotFoundError:
            return None, "head_record_missing"
        except (OSError, ValueError, KeyError, TypeError):
            return None, "head_record_damaged"

    def _remember_head(self, record: AuditRecord, previous: str | None) -> None:
        known, problem = self._read_head()
        if known is not None and known != previous and not self._exists(known):
            return  # entries were cut off earlier: keep the evidence instead of moving on
        if previous is None and record.seq == 1 and problem == "head_record_missing":
            problem = None  # the very first entry; after a wipe the numbering would go on instead
        try:
            tmp = self._head_file.with_suffix(".tmp")
            with tmp.open("w", encoding="ascii") as f:
                json.dump({"seq": record.seq, "hash": record.hash, "problem": problem}, f)
                f.flush()
                os.fsync(f.fileno())  # otherwise a power cut can leave an empty file behind
            tmp.replace(self._head_file)
        except OSError:
            log.exception("audit_head_not_saved")

    def _exists(self, hash_: str) -> bool:
        with self._engine.connect() as c:
            return bool(c.execute(text("SELECT 1 FROM audit_log WHERE hash = :h"), {"h": hash_}).scalar())
