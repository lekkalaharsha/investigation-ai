"""Reads the files the officer confirmed, stores the records, and reports what could not be read.

A job survives a restart: each file is stored in one transaction, and a file that is stored is not read
again. Nothing here runs unless an officer confirmed those files (FR-3.3).
"""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Connection, Engine, text

from app.core.errors import AppError
from app.logging_setup import get_logger
from app.parsers.child import read_here, read_in_child, stop_children
from app.parsers.fields import FIELDS, header_key, is_complete
from app.services.audit import AuditLog
from app.services.auth import Principal
from app.services.cases import as_officer
from app.services.evidence import file_below, folder_problem

__all__ = ["ImportService", "read_here", "read_in_child"]

TABLES = {
    "cdr": "cdr_records",
    "ipdr": "ipdr_sessions",
    "caf": "caf_subscribers",
    "bank": "bank_transactions",
    "other": "other_documents",
    "unknown": "other_documents",
}
_ALL_TABLES = [*sorted(set(TABLES.values())), "import_runs", "rejected_rows", "entity_index"]
# record type -> (field, kind in the cross-case index)
_ENTITIES = {
    "cdr": [("msisdn", "phone"), ("other_party", "phone"), ("imei", "imei")],
    "ipdr": [("subscriber_id", "phone"), ("public_ip", "ip"), ("dest_ip", "ip")],
    "caf": [("msisdn", "phone"), ("name", "name"), ("imei_activation", "imei")],
    "bank": [
        ("account_no", "account"),
        ("counterparty_acct", "account"),
        ("counterparty_name", "name"),
        ("counterparty_vpa", "vpa"),
    ],
}
_BATCH = 5000
log = get_logger()

Reader = Callable[[dict[str, Any]], dict[str, Any]]


class ImportService:
    def __init__(
        self,
        engine: Engine,
        audit: AuditLog,
        app_folder: Path,
        *,
        read: Reader = read_in_child,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._engine = engine
        self._audit = audit
        self._app_folder = app_folder
        self._read = read
        self._clock = clock
        self._stopping = False

    def stop(self) -> None:
        """What is being read is left queued and read again at the next start."""
        self._stopping = True
        stop_children()

    # -- the worker ------------------------------------------------------------------------------

    def run_pending(self) -> None:
        with self._engine.connect() as c:
            jobs = c.execute(text("SELECT job_id, officer_id FROM pending_jobs()")).all()
        for job in jobs:
            if self._stopping:
                return
            try:
                self._run(job.job_id, job.officer_id)
            except Exception:  # one job that cannot run must not hold back the others
                log.exception("job_failed")

    def _run(self, job_id: str, officer: str) -> None:
        with as_officer(self._engine, officer) as c:
            job = c.execute(
                text(
                    "UPDATE jobs SET status = 'running', attempts = attempts + 1, updated_at = now()"
                    " WHERE id = CAST(:j AS uuid) RETURNING case_id::text, params"
                ),
                {"j": job_id},
            ).first()
        if job is None:
            return
        ids = job.params["file_ids"]
        for file_id in ids:
            try:
                self._import(officer, job.case_id, job_id, file_id)
            except Exception:  # its transaction was rolled back: record the failure and go on
                log.exception("import_failed")
                self._give_up(officer, job.case_id, file_id)
            if self._stopping:
                return
        with as_officer(self._engine, officer) as c:
            failed = c.execute(
                text("SELECT count(*) FROM files WHERE id = ANY(CAST(:f AS uuid[])) AND status = 'failed'"),
                {"f": ids},
            ).scalar_one()
            c.execute(
                text("UPDATE jobs SET status = :s, updated_at = now() WHERE id = CAST(:j AS uuid)"),
                {"j": job_id, "s": "failed" if failed == len(ids) else "done"},
            )
            self._audit.append(
                "parse_done",
                user_id=officer,
                case_id=job.case_id,
                source_ref=job_id,
                payload={"files": len(ids), "failed": failed},
            )

    def _give_up(self, officer: str, case_id: str, file_id: str) -> None:
        with as_officer(self._engine, officer) as c:
            c.execute(
                text(
                    "UPDATE files SET status = 'failed', status_reason = 'import_failed', updated_at = now()"
                    " WHERE id = CAST(:f AS uuid) AND status = 'queued'"
                ),
                {"f": file_id},
            )
            self._audit.append(
                "file_parse_failed",
                user_id=officer,
                case_id=case_id,
                source_ref=file_id,
                payload={"reason": "import_failed"},
            )

    def _import(self, officer: str, case_id: str, job_id: str, file_id: str) -> None:
        with as_officer(self._engine, officer) as c:
            f = c.execute(
                text(
                    "SELECT folder, rel_path, sha256, record_type::text, status FROM files"
                    " WHERE id = CAST(:f AS uuid)"
                ),
                {"f": file_id},
            ).first()
            if f is None or f.status != "queued":
                return  # stored before the app was closed
            saved = c.execute(
                text("SELECT header, column_map FROM layouts WHERE record_type = CAST(:t AS record_type)"),
                {"t": f.record_type},
            ).all()
        result = self._read_file(
            f.folder, f.rel_path, f.record_type, [(r.header, r.column_map) for r in saved]
        )
        if self._stopping:
            return
        if result.get("sha256") and result["sha256"] != f.sha256:
            result = {"error": "changed_since_scan"}
        with as_officer(self._engine, officer) as c:
            self._store(c, officer, case_id, job_id, file_id, f, result)

    def _read_file(
        self, folder: str, rel_path: str, record_type: str, saved: list[tuple[list[str], dict[str, int]]]
    ) -> dict[str, Any]:
        problem = folder_problem(folder, self._app_folder)
        if problem:
            return {"error": problem}
        path = file_below(Path(folder), rel_path)
        if path is None:
            return {"error": "file_missing"}
        try:
            return self._read({"path": path, "record_type": record_type, "mapping": None, "saved": saved})
        except Exception:  # whatever goes wrong with one file, the others are still read (FR-3.5)
            if not self._stopping:
                log.warning("reader_failed")
            return {"error": "reader_crashed"}

    def _store(
        self,
        c: Connection,
        officer: str,
        case_id: str,
        job_id: str,
        file_id: str,
        f: Any,
        result: dict[str, Any],
    ) -> None:
        # Records of an earlier version of the same file give way to the new one.
        versions = list(
            c.execute(
                text(
                    "SELECT id::text FROM files WHERE case_id = CAST(:c AS uuid) AND folder = :folder"
                    " AND rel_path = :p"
                ),
                {"c": case_id, "folder": f.folder, "p": f.rel_path},
            ).scalars()
        )
        error = result.get("error")
        replaced = [file_id] if error else versions
        for table in _ALL_TABLES:
            c.execute(
                text(f"DELETE FROM {table} WHERE file_id = ANY(CAST(:f AS uuid[]))"),  # noqa: S608
                {"f": replaced},
            )
        records = [] if error else result["records"]
        rejected = [] if error else result["rejected"]
        keys = {"case_id": case_id, "file_id": file_id}
        _insert(c, TABLES[f.record_type], [_row(r) | keys for r in records])
        _insert(c, "rejected_rows", [_row(r) | keys for r in rejected])
        _insert(
            c, "entity_index", [e | keys | {"owner_id": officer} for e in _entities(f.record_type, records)]
        )
        run = keys | {
            "job_id": job_id,
            "rows_read": result.get("rows_read", 0),
            "rows_ok": len(records),
            "rows_rejected": len(rejected),
            "warnings": result.get("warnings", {}),
            "header": _clean(result.get("header")),
            "sample": _clean(result.get("sample", [])),
            "finished_at": self._clock().isoformat(),
        }
        _insert(c, "import_runs", [run])
        status = "failed" if error else "parsed"
        c.execute(
            text(
                "UPDATE files SET status = :s, status_reason = :r, updated_at = now(),"
                " integrity = CASE WHEN :r = 'changed_since_scan' THEN 'unverified' ELSE integrity END"
                " WHERE id = CAST(:f AS uuid)"
            ),
            {"s": status, "r": error, "f": file_id},
        )
        self._audit.append(
            "file_parse_failed" if error else "file_parsed",
            user_id=officer,
            case_id=case_id,
            source_ref=file_id,
            payload={"reason": error} if error else {"rows": len(records), "rejected": len(rejected)},
        )

    # -- what the officer sees --------------------------------------------------------------------

    def summary(self, who: Principal, case_id: str) -> list[dict[str, Any]]:
        with as_officer(self._engine, who.user_id) as c:
            _need_case(c, case_id)
            rows = c.execute(
                text(
                    "SELECT f.id::text AS file_id, f.rel_path, f.record_type::text, f.status,"
                    " f.status_reason AS reason, r.rows_read, r.rows_ok, r.rows_rejected, r.warnings, r.header,"
                    " r.sample FROM files f JOIN cases k ON k.id = f.case_id AND k.evidence_folder = f.folder"
                    " LEFT JOIN import_runs r ON r.file_id = f.id WHERE f.case_id = CAST(:c AS uuid)"
                    " AND f.status IN ('queued', 'parsed', 'failed') AND f.integrity <> 'changed'"
                    " ORDER BY f.rel_path"
                ),
                {"c": case_id},
            )
            return [dict(r) | {"fields": FIELDS.get(r["record_type"], [])} for r in rows.mappings()]

    def rejected(self, who: Principal, case_id: str, file_id: str) -> list[dict[str, Any]]:
        with as_officer(self._engine, who.user_id) as c:
            _need_case(c, case_id)
            rows = c.execute(
                text(
                    "SELECT row_no, page_no, reason, raw FROM rejected_rows WHERE case_id = CAST(:c AS uuid)"
                    " AND file_id = CAST(:f AS uuid) ORDER BY row_no LIMIT 1000"
                ),
                {"c": case_id, "f": file_id},
            )
            return [dict(r) for r in rows.mappings()]

    def confirm_columns(self, who: Principal, case_id: str, file_id: str, mapping: dict[str, int]) -> str:
        """The officer says which column holds what. Remembered for files with the same header."""
        with as_officer(self._engine, who.user_id) as c:
            case = _need_case(c, case_id)
            if case.status == "closed":
                raise AppError(409, "case_closed")
            f = c.execute(
                text(
                    "SELECT f.record_type::text, r.header FROM files f JOIN import_runs r ON r.file_id = f.id"
                    " WHERE f.id = CAST(:f AS uuid) AND f.case_id = CAST(:c AS uuid)"
                    " AND f.status = 'failed' AND f.status_reason = 'unknown_layout' FOR UPDATE OF f"
                ),
                {"f": file_id, "c": case_id},
            ).first()
            if f is None:
                raise AppError(409, "file_not_ready")
            known = set(FIELDS.get(f.record_type, []))
            if (
                not set(mapping) <= known
                or any(not 0 <= i < len(f.header) for i in mapping.values())
                or len(set(mapping.values())) != len(mapping)
                or not is_complete(f.record_type, mapping)
            ):
                raise AppError(422, "mapping_incomplete")
            header = [header_key(cell) for cell in f.header]
            while header and not header[-1]:
                header.pop()
            c.execute(
                text(
                    "INSERT INTO layouts (owner_id, record_type, header, column_map) VALUES (CAST(:o AS uuid),"
                    " CAST(:t AS record_type), CAST(:h AS jsonb), CAST(:m AS jsonb))"
                    " ON CONFLICT (owner_id, record_type, header) DO UPDATE SET column_map = excluded.column_map"
                ),
                {"o": who.user_id, "t": f.record_type, "h": json.dumps(header), "m": json.dumps(mapping)},
            )
            c.execute(
                text("UPDATE files SET status = 'queued', status_reason = NULL WHERE id = CAST(:f AS uuid)"),
                {"f": file_id},
            )
            job_id: str = c.execute(
                text(
                    "INSERT INTO jobs (case_id, kind, params, created_by) VALUES (CAST(:c AS uuid), 'parse',"
                    " CAST(:p AS jsonb), CAST(:u AS uuid)) RETURNING id::text"
                ),
                {"c": case_id, "p": json.dumps({"file_ids": [file_id]}), "u": who.user_id},
            ).scalar_one()
            self._audit.append("layout_confirmed", user_id=who.user_id, case_id=case_id, source_ref=file_id)
            return job_id


def _need_case(c: Connection, case_id: str) -> Any:
    case = c.execute(text("SELECT status FROM cases WHERE id = CAST(:c AS uuid)"), {"c": case_id}).first()
    if case is None:
        raise AppError(404, "case_not_found")
    return case


def _clean(value: Any) -> Any:
    """PostgreSQL text cannot hold the NUL character that damaged files contain."""
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return value.replace("\x00", "") if isinstance(value, str) else value


def _row(record: dict[str, Any]) -> dict[str, Any]:
    out = {k: _clean(v) for k, v in record.items()}
    for key in ("start_ts", "end_ts", "txn_ts"):
        if out.get(key):
            out[key] += "+05:30"  # the records are in Indian time
    return out


def _insert(c: Connection, table: str, rows: list[dict[str, Any]]) -> None:
    """Keys are column names. COPY cannot be used with row-level security; this is nearly as fast."""
    sql = text(
        f"INSERT INTO {table} SELECT * FROM jsonb_populate_recordset(NULL::{table}, CAST(:r AS jsonb))"  # noqa: S608 - fixed table names
    )
    for start in range(0, len(rows), _BATCH):
        c.execute(sql, {"r": json.dumps(rows[start : start + _BATCH])})


def _entities(record_type: str, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One entry per number, account, name or address in the file, pointing at its first row."""
    found: dict[tuple[str, str], dict[str, Any]] = {}
    for record in records:
        for name, kind in _ENTITIES.get(record_type, []):
            value = _clean(record.get(name) or "").strip()[:200]  # an index entry has a size limit
            if kind in ("name", "vpa"):
                value = " ".join(value.lower().split())
            if not value or (kind == "phone" and not (value.isdigit() and len(value) >= 10)):
                continue
            entry = found.setdefault(
                (kind, value),
                {
                    "kind": kind,
                    "value_norm": value,
                    "row_no": record["row_no"],
                    "page_no": record["page_no"],
                    "hits": 0,
                },
            )
            entry["hits"] += 1
    return list(found.values())
