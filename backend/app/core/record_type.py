"""Recognises CDR, IPDR, CAF and bank statements by their column titles (FR-3.4)."""

import re
from collections.abc import Sequence
from typing import Literal

RecordType = Literal["cdr", "ipdr", "caf", "bank", "other", "unknown"]
HEADER_SEARCH_ROWS = 50

_NOT_WORD = re.compile(r"[^a-z0-9|]+")


def _any(*words: str) -> re.Pattern[str]:
    return re.compile(r"\b(" + "|".join(words) + r")\b")


_IP_OR_PORT = r" (ip|port)( address| no)?"
_CONCEPTS: dict[str, dict[str, re.Pattern[str]]] = {
    "ipdr": {
        "source": _any("(private|source|src|internal)" + _IP_OR_PORT),
        "public": _any("(public|nat|natted|translated|external)" + _IP_OR_PORT),
        "destination": _any("(destination|dest|dst|remote|server)" + _IP_OR_PORT),
        "session": _any("session (start|end)", "bytes (up|down)", "(up|down)link", "start time", "end time"),
    },
    "cdr": {
        "calling": _any("calling", "caller", "a (party|number|no)", "msisdn", "target( no| number)?"),
        "called": _any("called", "b (party|number|no)", "other party", "dial+ed"),
        "duration": _any("dur", "duration"),
        "call_type": _any("call type", "type", "direction"),
        "device": _any("imei", "imsi"),
        "cell": _any("cell", "cgi", "tower", "lac"),
    },
    "bank": {
        "balance": _any("bal", "balance"),
        "amount": _any("debits?", "credits?", "withdrawals?", "deposits?", "dr", "cr", "amount"),
        "text": _any("description", "narration", "particulars", "remarks", "details"),
        "date": _any("date"),
    },
    "caf": {
        "name": _any("(subscriber|customer|holder|applicant)( s)? name", "name of (subscriber|customer|applicant)"),
        "family": _any("father", "spouse", "husband", "guardian"),
        "birth": _any("dob", "date of birth"),
        "address": _any("address"),
        "identity": _any("(id|poi|poa) (type|number|no|proof)", "aadhaar", "aadhar"),
        "sim": _any("iccid", "sim( no| number)?", "activation( date)?"),
    },
}  # fmt: skip


def _is(kind: str, hits: set[str]) -> bool:
    if kind == "ipdr":
        return len(hits & {"source", "public", "destination"}) >= 2
    if kind == "cdr":
        return {"calling", "called"} <= hits and bool(hits & {"duration", "call_type"})
    if kind == "bank":
        return {"balance", "amount"} <= hits and bool(hits & {"text", "date"})
    return "name" in hits and len(hits) >= 3


def detect_record_type(rows: Sequence[Sequence[object]]) -> tuple[RecordType, int | None]:
    """(type, index of the header row). Rows above the header are normal in operator exports."""
    best: tuple[int, RecordType, int | None] = (0, "other", None)
    for index, row in enumerate(rows[:HEADER_SEARCH_ROWS]):
        line = " | ".join("" if cell is None else str(cell) for cell in row).lower()
        line = _NOT_WORD.sub(" ", line)
        for kind, concepts in _CONCEPTS.items():
            hits = {name for name, pattern in concepts.items() if pattern.search(line)}
            if _is(kind, hits) and len(hits) > best[0]:
                best = (len(hits), kind, index)  # type: ignore[assignment]
    return best[1], best[2]
