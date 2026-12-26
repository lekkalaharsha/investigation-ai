"""Hash chain for the audit log (FR-13.2). Each row's hash covers its content and the previous row's hash."""

import hashlib
import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from typing import Any

GENESIS = "0" * 64
_KEY = re.compile(r"[a-z][a-z0-9_]{0,40}")
_TOKEN = re.compile(r"[a-z][a-z_]{0,40}")


@dataclass(frozen=True)
class AuditRecord:
    seq: int
    ts: datetime
    user_id: str | None
    computer_name: str
    action: str
    case_id: str | None
    source_ref: str | None
    payload: Mapping[str, Any]
    model_release_id: str | None
    prev_hash: str
    hash: str


def check_payload(payload: Mapping[str, Any]) -> None:
    """Only counts, flags and fixed lower-case names: nothing that could carry a case value."""
    for key, value in payload.items():
        ok = isinstance(value, bool) or value is None
        ok = ok or (isinstance(value, int) and abs(value) < 10**8)
        ok = ok or (isinstance(value, str) and bool(_TOKEN.fullmatch(value)))
        if not ok or not _KEY.fullmatch(key):
            raise ValueError("audit payload may hold only counts, flags and fixed names")


def compute_hash(r: AuditRecord) -> str:
    body = asdict(r)
    del body["hash"]
    body["ts"] = r.ts.astimezone(UTC).isoformat(timespec="microseconds")
    body["payload"] = dict(r.payload)
    text = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def seal(r: AuditRecord) -> AuditRecord:
    return replace(r, hash=compute_hash(r))


def find_break(rows: Iterable[AuditRecord]) -> int | None:
    """Sequence number of the first row that does not fit the chain, or None when it is intact."""
    prev = GENESIS
    for r in rows:
        if r.prev_hash != prev or compute_hash(r) != r.hash:
            return r.seq
        prev = r.hash
    return None
