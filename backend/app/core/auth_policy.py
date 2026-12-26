"""Lockout, idle and password rules (FR-1.4). Pure functions: the caller supplies the clock."""

import re
from datetime import datetime, timedelta

_USERNAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{2,63}")
MAX_PASSWORD = 128


def after_failure(
    failures: int, now: datetime, *, max_failures: int, lockout: timedelta
) -> tuple[int, datetime | None]:
    failures += 1
    return (0, now + lockout) if failures >= max_failures else (failures, None)


def is_locked_out(locked_until: datetime | None, now: datetime) -> bool:
    return locked_until is not None and now < locked_until


def is_idle(last_seen: datetime, now: datetime, limit: timedelta) -> bool:
    # A clock set back by more than a minute would otherwise keep the screen unlocked.
    return now - last_seen >= limit or now < last_seen - timedelta(minutes=1)


def username_problem(name: str) -> str | None:
    return None if _USERNAME.fullmatch(name) else "username_format"


def password_problem(password: str, *, username: str, min_length: int) -> str | None:
    if len(password) < min_length:
        return "password_too_short"
    if len(password) > MAX_PASSWORD:
        return "password_too_long"
    if len(set(password)) < 5:
        return "password_too_simple"
    if username and username.lower() in password.lower():
        return "password_contains_username"
    return None
