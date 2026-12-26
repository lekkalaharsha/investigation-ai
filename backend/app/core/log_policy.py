"""Allow-list for log lines (NFR-Sec): only ids, counts, durations and fixed names. Never case values."""

import re
from collections.abc import Mapping
from typing import Any

REDACTED = "[redacted]"

_UUID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_PY_NAME = re.compile(r"[A-Za-z_][A-Za-z_.]{0,63}")
_TIMESTAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(Z|\+00:00)")
_WHERE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,60}\.py:\d{1,5}")
_LONG_DIGITS = re.compile(r"\d{9,}")

# The only words that may be logged. A new log line adds its name here; test_log_policy.py checks that.
EVENTS = {
    "app_start_failed",
    "app_started",
    "app_stop_failed",
    "app_stopped",
    "audit_head_not_saved",
    "classify_failed",
    "import_failed",
    "job_failed",
    "library_message",
    "model_start_failed",
    "model_not_verified",
    "postgres_initialised",
    "postgres_left_over_stopped",
    "postgres_start_retry",
    "postgres_started",
    "reader_failed",
    "smartscreen_off",
    "window_failed",
    "window_loaded",
}
_WORDS = {"event": EVENTS, "level": {"debug", "info", "warning", "error", "critical"}}
_IDS = {"user_id", "session_id", "case_id", "file_id", "job_id"}
_NUMBERS = {
    "rows",
    "count",
    "rejected",
    "warnings",
    "attempt",
    "port",
    "status_code",
    "exit_code",
    "duration_ms",
    "dropped_fields",
}
_PATTERNS = {"error_type": _PY_NAME, "logger": _PY_NAME, "ts": _TIMESTAMP, "where": _WHERE}
MAX_NUMBER = 10**8  # phone, account and IMEI numbers are all longer than this


def _safe(field: str, value: Any) -> bool:
    if value is None or isinstance(value, bool):
        return True
    if field in _NUMBERS:
        return isinstance(value, int | float) and abs(value) < MAX_NUMBER
    if not isinstance(value, str):
        return False
    if field in _IDS:
        return bool(_UUID.fullmatch(value))
    if field in _WORDS:
        return value in _WORDS[field]
    return bool(_PATTERNS[field].fullmatch(value)) and (field == "ts" or not _LONG_DIGITS.search(value))


def clean_event(event: Mapping[str, Any]) -> dict[str, Any]:
    """Keep allow-listed fields, redact unsafe values and count what was dropped."""
    known = _WORDS.keys() | _IDS | _NUMBERS | _PATTERNS.keys()
    out = {k: (v if _safe(k, v) else REDACTED) for k, v in event.items() if k in known}
    dropped = len(event) - len(out)
    if dropped:
        out["dropped_fields"] = dropped
    return out
