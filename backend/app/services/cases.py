"""Cases, their one evidence folder, the inventory and the officer's go-ahead to parse (FR-2, 3, 4)."""

import json
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import IntegrityError

from app.core.errors import AppError
from app.services.audit import AuditLog
from app.services.auth import Principal
from app.services.evidence import Found, folder_problem, overlaps, scan_folder, sha256_of

DETAILS = ("crime_no", "incident_date", "station", "district", "description")
_INDIA = ZoneInfo("Asia/Kolkata")


@contextmanager
def as_officer(engine: Engine, user_id: str) -> Iterator[Connection]:
    """A transaction that can see only this officer's cases (row-level security)."""
    with engine.begin() as c:
        c.execute(text("SELECT set_config('app.user_id', :u, true)"), {"u": user_id})
        yield c


class CaseService:
    def __init__(
        self,
        engine: Engine,
        audit: AuditLog,
        app_folder: Path,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._engine = engine
        self._audit = audit
        self._app_folder = app_folder
        self._clock = clock
        self._opened: set[tuple[str, str]] = set()  # (session, case) already recorded as opened

    # -- cases --------------------------------------------------------------------------------------

    def create(self, who: Principal, details: dict[str, Any]) -> str:
        details = self._checked(details)
        with as_officer(self._engine, who.user_id) as c:
            try:
                case_id: str = c.execute(
                    text(
                        "INSERT INTO cases (owner_id, crime_no, incident_date, station, district, description,"
                        " last_activity_at) VALUES (CAST(:owner AS uuid), :crime_no, :incident_date, :station,"
                        " :district, :description, :now) RETURNING id::text"
                    ),
                    details | {"owner": who.user_id, "now": self._clock()},
                ).scalar_one()
            except IntegrityError as e:
                raise AppError(409, "crime_no_taken") from e
            self._audit.append("case_created", user_id=who.user_id, case_id=case_id)
            return case_id

    def update(self, who: Principal, case_id: str, changes: dict[str, Any]) -> None:
        with self._change(who, case_id) as (c, case):
            details = self._checked({k: case[k] for k in DETAILS} | changes)
            try:
                c.execute(
                    text(
                        "UPDATE cases SET crime_no = :crime_no, incident_date = :incident_date,"
                        " station = :station, district = :district, description = :description"
                        " WHERE id = CAST(:id AS uuid)"
                    ),
                    details | {"id": case_id},
                )
            except IntegrityError as e:
                raise AppError(409, "crime_no_taken") from e
            self._audit.append("case_updated", user_id=who.user_id, case_id=case_id)

    def set_status(self, who: Principal, case_id: str, status: str) -> None:
        with self._scan_lock(case_id), self._change(who, case_id, even_closed=True) as (c, case):
            if case["status"] == status:
                return
            c.execute(
                text("UPDATE cases SET status = :s WHERE id = CAST(:id AS uuid)"),
                {"s": status, "id": case_id},
            )
            action = "case_closed" if status == "closed" else "case_reopened"
            self._audit.append(action, user_id=who.user_id, case_id=case_id)

    def list_cases(self, who: Principal) -> list[dict[str, Any]]:
        with as_officer(self._engine, who.user_id) as c:
            rows = c.execute(
                text(
                    "SELECT id::text, crime_no, incident_date, station, district, status, last_activity_at,"
                    " (SELECT count(*) FROM files f WHERE f.case_id = cases.id AND f.folder = cases.evidence_folder AND integrity <> 'changed'"
                    " AND (sha256 IS NOT NULL OR integrity IN ('ok', 'unverified')))"
                    " AS files FROM cases ORDER BY last_activity_at DESC, crime_no"
                )
            )
            return [dict(r) for r in rows.mappings()]

    def open_case(self, who: Principal, case_id: str, *, reload: bool = False) -> dict[str, Any]:
        with as_officer(self._engine, who.user_id) as c:
            case = self._get(c, case_id)
            job = (
                c.execute(
                    text(
                        "SELECT id::text, status, jsonb_array_length(params -> 'file_ids') AS files,"
                        " (SELECT count(*) FROM files f WHERE f.status IN ('parsed', 'failed') AND f.id::text IN"
                        " (SELECT jsonb_array_elements_text(j.params -> 'file_ids'))) AS done FROM jobs j"
                        " WHERE case_id = CAST(:id AS uuid) AND kind = 'parse' ORDER BY created_at DESC LIMIT 1"
                    ),
                    {"id": case_id},
                )
                .mappings()
                .first()
            )
            fixed = c.execute(
                text("SELECT EXISTS (SELECT 1 FROM jobs WHERE case_id = CAST(:id AS uuid))"), {"id": case_id}
            ).scalar_one()
        # A screen refresh is not the officer opening the case. The first read in a session always counts.
        if not reload or (who.session_id, case_id) not in self._opened:
            self._audit.append("case_opened", user_id=who.user_id, case_id=case_id)
            self._opened.add((who.session_id, case_id))
        shown = (*DETAILS, "status", "evidence_folder", "last_activity_at", "scan_complete")
        extra = {"parse_job": dict(job) if job else None, "folder_fixed": fixed}
        return {"id": case_id} | {k: case[k] for k in shown} | extra

    def history(self, who: Principal, case_id: str) -> list[dict[str, Any]]:
        with as_officer(self._engine, who.user_id) as c:
            self._get(c, case_id)
        return [
            {"ts": r.ts, "action": r.action, "source_ref": r.source_ref, "payload": dict(r.payload)}
            for r in self._audit.of_case(case_id)
        ]

    def _checked(self, details: dict[str, Any]) -> dict[str, Any]:
        clean: dict[str, Any] = {k: v.strip() if isinstance(v, str) else v for k, v in details.items()}
        for field in ("crime_no", "station", "district"):
            if not clean[field]:
                raise AppError(422, f"{field}_missing")
        if clean["incident_date"] > self._clock().astimezone(_INDIA).date():
            raise AppError(422, "incident_date_in_future")
        return clean

    def _get(self, c: Connection, case_id: str, *, lock: bool = False) -> dict[str, Any]:
        sql = "SELECT * FROM cases WHERE id = CAST(:id AS uuid)"
        if lock:
            sql += " FOR UPDATE"
        row = c.execute(text(sql), {"id": case_id}).mappings().first()
        if row is None:
            raise AppError(404, "case_not_found")  # also when it belongs to someone else
        return dict(row)

    @contextmanager
    def _change(
        self, who: Principal, case_id: str, *, even_closed: bool = False
    ) -> Iterator[tuple[Connection, dict[str, Any]]]:
        with as_officer(self._engine, who.user_id) as c:
            case = self._get(c, case_id, lock=True)
            if case["status"] == "closed" and not even_closed:
                raise AppError(409, "case_closed")
            yield c, case
            c.execute(
                text(
                    "UPDATE cases SET last_activity_at = :n, updated_at = now() WHERE id = CAST(:id AS uuid)"
                ),
                {"n": self._clock(), "id": case_id},
            )

    # -- evidence folder ----------------------------------------------------------------------------

    def assign_folder(self, who: Principal, case_id: str, path: str) -> dict[str, int]:
        """The officer chose this folder by hand (FR-2.2). Scans it straight away (FR-3.1)."""
        with self._scan_lock(case_id):
            self._assign(who, case_id, path)
            return self._scan(who, case_id)

    def _assign(self, who: Principal, case_id: str, path: str) -> None:
        with self._change(who, case_id) as (c, case):
            problem = folder_problem(path, self._app_folder)
            if problem:
                raise AppError(422, problem)
            folder = Path(path).resolve()
            others = c.execute(
                text(
                    "SELECT evidence_folder FROM cases WHERE id <> CAST(:id AS uuid) AND evidence_folder <> ''"
                ),
                {"id": case_id},
            ).scalars()
            if any(overlaps(folder, Path(o)) for o in others):
                raise AppError(409, "folder_in_use")
            same = case["evidence_folder"] == str(folder)
            if (
                case["evidence_folder"]
                and not same
                and c.execute(
                    text("SELECT EXISTS (SELECT 1 FROM jobs WHERE case_id = CAST(:id AS uuid))"),
                    {"id": case_id},
                ).scalar_one()
            ):
                self._move(c, who, case_id, case["evidence_folder"], folder)
            elif not same:
                c.execute(
                    text("UPDATE cases SET evidence_folder = :f WHERE id = CAST(:id AS uuid)"),
                    {"f": str(folder), "id": case_id},
                )
                action = "folder_changed" if case["evidence_folder"] else "folder_assigned"
                self._audit.append(action, user_id=who.user_id, case_id=case_id)

    def _move(self, c: Connection, who: Principal, case_id: str, old: str, new: Path) -> None:
        """After an import the folder is fixed, unless it is the same files at a new place, such as a
        drive that got another letter. Every imported file must be there with the same hash."""
        confirmed = c.execute(
            text(
                "SELECT rel_path, sha256 FROM files WHERE case_id = CAST(:id AS uuid) AND folder = :f"
                " AND status IN ('queued', 'parsed', 'failed') AND integrity <> 'changed'"
            ),
            {"id": case_id, "f": old},
        ).all()
        if not confirmed or any(sha256_of(new, f.rel_path) != f.sha256 for f in confirmed):
            raise AppError(409, "folder_fixed")
        # Records made while the case pointed at the new place before are history now.
        c.execute(
            text("UPDATE files SET integrity = 'changed' WHERE case_id = CAST(:id AS uuid) AND folder = :f"),
            {"id": case_id, "f": str(new)},
        )
        c.execute(
            text("UPDATE files SET folder = :new WHERE case_id = CAST(:id AS uuid) AND folder = :old"),
            {"id": case_id, "old": old, "new": str(new)},
        )
        c.execute(
            text("UPDATE cases SET evidence_folder = :f WHERE id = CAST(:id AS uuid)"),
            {"f": str(new), "id": case_id},
        )
        self._audit.append(
            "folder_moved", user_id=who.user_id, case_id=case_id, payload={"files": len(confirmed)}
        )

    def scan(self, who: Principal, case_id: str) -> dict[str, int]:
        """Lists and hashes every file, then waits: nothing is parsed (FR-3.2, 3.3)."""
        with self._scan_lock(case_id):
            return self._scan(who, case_id)

    @contextmanager
    def _scan_lock(self, case_id: str) -> Iterator[None]:
        """One at a time: a folder is not changed and a case is not closed while its files are read."""
        with self._engine.connect() as guard:
            key = {"k": f"scan {case_id}"}
            if not guard.execute(text("SELECT pg_try_advisory_lock(hashtextextended(:k, 0))"), key).scalar():
                raise AppError(409, "scan_running")
            try:
                yield
            finally:
                guard.execute(text("SELECT pg_advisory_unlock(hashtextextended(:k, 0))"), key)

    def _scan(self, who: Principal, case_id: str) -> dict[str, int]:
        with self._change(who, case_id) as (c, case):
            if not case["evidence_folder"]:
                raise AppError(409, "no_folder")
            problem = folder_problem(case["evidence_folder"], self._app_folder)
            if problem:
                raise AppError(409, problem)
            c.execute(
                text("UPDATE cases SET scan_complete = false WHERE id = CAST(:id AS uuid)"), {"id": case_id}
            )
            self._audit.append("scan_started", user_id=who.user_id, case_id=case_id)
        folder: str = case["evidence_folder"]
        seen: list[str] = []
        closed_folders: list[str] = []
        changed = 0
        for found in scan_folder(Path(folder), exclude=[self._app_folder]):
            # One transaction per file, so the officer sees progress and nothing is lost on a crash.
            with as_officer(self._engine, who.user_id) as c:
                changed += self._record(c, who, case_id, folder, found)
            seen.append(found.rel_path)
            if found.status == "unreadable" and found.sha256 is None:
                closed_folders.append(found.rel_path.rstrip("/") + "/")
        with self._change(who, case_id) as (c, _):
            # What is inside a folder that cannot be opened was not seen, which is not the same as gone.
            for prefix in closed_folders:
                c.execute(
                    text(
                        "UPDATE files SET integrity = 'unverified', last_checked_at = :n WHERE"
                        " case_id = CAST(:id AS uuid) AND folder = :folder AND integrity = 'ok'"
                        " AND starts_with(rel_path, :p)"
                    ),
                    {"id": case_id, "folder": folder, "p": prefix, "n": self._clock()},
                )
                seen += c.execute(
                    text(
                        "SELECT rel_path FROM files WHERE case_id = CAST(:id AS uuid) AND folder = :folder"
                        " AND starts_with(rel_path, :p)"
                    ),
                    {"id": case_id, "folder": folder, "p": prefix},
                ).scalars()
            c.execute(
                text("UPDATE cases SET scan_complete = true WHERE id = CAST(:id AS uuid)"), {"id": case_id}
            )
            c.execute(
                text(
                    "UPDATE files SET integrity = 'missing', last_checked_at = :n, updated_at = now()"
                    " WHERE case_id = CAST(:id AS uuid) AND folder = :folder AND rel_path <> ALL(:seen)"
                    " AND integrity IN ('ok', 'unverified')"
                ),
                {"id": case_id, "folder": folder, "seen": seen, "n": self._clock()},
            )
            rows = c.execute(
                text(
                    "SELECT status, integrity FROM files WHERE case_id = CAST(:id AS uuid) AND folder = :folder"
                    " AND (sha256 IS NOT NULL OR integrity IN ('ok', 'unverified'))"
                ),
                {"id": case_id, "folder": folder},
            ).all()
            present = Counter(r.status for r in rows if r.integrity == "ok")
            summary = {
                "files": sum(present.values()),
                "ready": present["ready"],
                "needs_ocr": present["needs_ocr"],
                "unsupported": present["unsupported"],
                "unreadable": present["unreadable"],
                "changed": changed,
                "missing": sum(r.integrity == "missing" for r in rows),
                "unverified": sum(r.integrity == "unverified" for r in rows),
            }
            self._audit.append("scan_done", user_id=who.user_id, case_id=case_id, payload=summary)
        return summary

    def _record(self, c: Connection, who: Principal, case_id: str, folder: str, f: Found) -> bool:
        """Store a file, or compare it with what was recorded at first read. True if its content changed."""
        old = c.execute(
            text(
                "SELECT id::text, sha256 FROM files WHERE case_id = CAST(:id AS uuid) AND rel_path = :p"
                " AND folder = :folder AND integrity <> 'changed'"
            ),
            {"id": case_id, "folder": folder, "p": f.rel_path},
        ).first()
        now = self._clock()
        if old and (old.sha256 == f.sha256 or f.sha256 is None):
            # The first record stands. A file that cannot be read right now has not been shown to be unchanged.
            c.execute(
                text("UPDATE files SET integrity = :state, last_checked_at = :n WHERE id = CAST(:f AS uuid)"),
                {"f": old.id, "n": now, "state": "ok" if old.sha256 == f.sha256 else "unverified"},
            )
            return False
        if old:
            c.execute(
                text(
                    "UPDATE files SET integrity = 'changed', updated_at = now() WHERE id = CAST(:f AS uuid)"
                ),
                {"f": old.id},
            )
            if old.sha256:
                self._audit.append(
                    "evidence_changed", user_id=who.user_id, case_id=case_id, source_ref=old.id
                )
        c.execute(
            text(
                "INSERT INTO files (case_id, folder, rel_path, size, mtime, sha256, first_read_at, last_checked_at, kind,"
                " detected_type, record_type, status, status_reason) VALUES (CAST(:id AS uuid), :folder, :rel_path, :size,"
                " :mtime, :sha256, :now, :now, :kind, CAST(:record_type AS record_type),"
                " CAST(:record_type AS record_type), :status, :reason)"
            ),
            f.__dict__ | {"id": case_id, "folder": folder, "now": now},
        )
        return bool(old and old.sha256)

    def files(self, who: Principal, case_id: str) -> list[dict[str, Any]]:
        with as_officer(self._engine, who.user_id) as c:
            folder = self._get(c, case_id)["evidence_folder"]
            rows = c.execute(
                text(
                    "SELECT id::text, rel_path, size, mtime, sha256, first_read_at, last_checked_at, kind,"
                    " detected_type::text, record_type::text, type_corrected_by IS NOT NULL AS type_corrected,"
                    " status, status_reason, integrity FROM files WHERE case_id = CAST(:id AS uuid)"
                    " AND folder = :folder AND (sha256 IS NOT NULL OR integrity IN ('ok', 'unverified')) ORDER BY rel_path, first_read_at"
                ),
                {"id": case_id, "folder": folder},
            )
            files = [dict(r) for r in rows.mappings()]
        # The shortest name counts as the original of identical files, so "x.csv" wins over "x copy.csv".
        first: dict[str, str] = {}
        imported = ("queued", "parsed")  # an imported file stays the original of its copies
        for f in sorted(
            files, key=lambda f: (f["status"] not in imported, len(f["rel_path"]), f["rel_path"])
        ):
            if f["sha256"] and (f["integrity"] == "ok" or f["status"] in imported):
                original = first.setdefault(f["sha256"], f["rel_path"])
                f["same_as"] = original if original != f["rel_path"] else None
            else:
                f["same_as"] = None
        return files

    def correct_type(self, who: Principal, case_id: str, file_id: str, record_type: str) -> None:
        with self._change(who, case_id) as (c, case):
            f = c.execute(
                text(
                    "SELECT status, record_type::text FROM files WHERE id = CAST(:f AS uuid)"
                    " AND case_id = CAST(:id AS uuid) AND folder = :folder FOR UPDATE"
                ),
                {"f": file_id, "id": case_id, "folder": case["evidence_folder"]},
            ).first()
            if f is None:
                raise AppError(404, "file_not_found")
            if f.status not in ("ready", "needs_ocr", "failed"):
                raise AppError(409, "file_not_ready")
            c.execute(
                text(
                    "UPDATE files SET record_type = CAST(:t AS record_type), type_corrected_by = CAST(:u AS uuid),"
                    " updated_at = now() WHERE id = CAST(:f AS uuid)"
                ),
                {"t": record_type, "u": who.user_id, "f": file_id},
            )
            self._audit.append(
                "file_type_corrected",
                user_id=who.user_id,
                case_id=case_id,
                source_ref=file_id,
                payload={"from": f.record_type, "to": record_type},
            )

    def confirm_parse(self, who: Principal, case_id: str, file_ids: list[str]) -> str:
        """The officer's go-ahead for exactly these files (FR-3.3). Nothing else ever starts a parse."""
        ids = sorted(set(file_ids))
        if not ids:
            raise AppError(422, "nothing_selected")
        with self._change(who, case_id) as (c, case):
            if not case["scan_complete"]:
                raise AppError(409, "scan_incomplete")
            rows = c.execute(
                text(
                    "SELECT status, integrity, sha256 FROM files WHERE case_id = CAST(:id AS uuid)"
                    " AND folder = :folder AND id = ANY(CAST(:f AS uuid[])) FOR UPDATE"
                ),
                {"id": case_id, "folder": case["evidence_folder"], "f": ids},
            ).all()
            if len(rows) != len(ids):
                raise AppError(404, "file_not_found")
            if any(r.status not in ("ready", "failed") or r.integrity != "ok" for r in rows):
                raise AppError(409, "file_not_ready")
            imported = c.execute(
                text(
                    "SELECT sha256 FROM files WHERE case_id = CAST(:id AS uuid) AND folder = :folder"
                    " AND status IN ('queued', 'parsed') AND integrity <> 'changed'"
                ),
                {"id": case_id, "folder": case["evidence_folder"]},
            ).scalars()
            if len({r.sha256 for r in rows}) != len(rows) or {r.sha256 for r in rows} & set(imported):
                raise AppError(409, "same_file_twice")
            c.execute(
                text(
                    "UPDATE files SET status = 'queued', status_reason = NULL, updated_at = now()"
                    " WHERE id = ANY(CAST(:f AS uuid[]))"
                ),
                {"f": ids},
            )
            job_id: str = c.execute(
                text(
                    "INSERT INTO jobs (case_id, kind, params, created_by) VALUES (CAST(:id AS uuid), 'parse',"
                    " CAST(:p AS jsonb), CAST(:u AS uuid)) RETURNING id::text"
                ),
                {"id": case_id, "p": json.dumps({"file_ids": ids}), "u": who.user_id},
            ).scalar_one()
            self._audit.append(
                "parse_confirmed",
                user_id=who.user_id,
                case_id=case_id,
                source_ref=job_id,
                payload={"files": len(ids)},
            )
            return job_id
