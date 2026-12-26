"""M0.5 - pure lockout and idle rules."""

from datetime import UTC, datetime, timedelta

import pytest

from app.core.auth_policy import after_failure, is_idle, is_locked_out, password_problem, username_problem

NOW = datetime(2026, 12, 28, 9, 0, tzinfo=UTC)


def test_fifth_failure_locks_the_account() -> None:
    fails, until = 0, None
    for _ in range(4):
        fails, until = after_failure(fails, NOW, max_failures=5, lockout=timedelta(minutes=15))
        assert until is None
    fails, until = after_failure(fails, NOW, max_failures=5, lockout=timedelta(minutes=15))
    assert until == NOW + timedelta(minutes=15)
    assert fails == 0  # a fresh set of attempts once the lockout ends


def test_lockout_ends_exactly_at_the_deadline() -> None:
    until = NOW + timedelta(minutes=15)
    assert is_locked_out(until, until - timedelta(seconds=1))
    assert not is_locked_out(until, until)
    assert not is_locked_out(None, NOW)


def test_idle_boundary() -> None:
    limit = timedelta(minutes=30)
    assert not is_idle(NOW, NOW + limit - timedelta(seconds=1), limit)
    assert is_idle(NOW, NOW + limit, limit)


def test_clock_moved_backwards_locks() -> None:
    assert is_idle(NOW, NOW - timedelta(minutes=2), timedelta(minutes=30))


@pytest.mark.parametrize("pw", ["", "short", "inspector1", "aaaaaaaaaaaa", " " * 12, "x" * 200])
def test_weak_passwords_are_refused(pw: str) -> None:
    assert password_problem(pw, username="inspector1", min_length=10)


@pytest.mark.parametrize("pw", ["correct horse battery", "தமிழ்நாடு-காவல்-2026"])
def test_reasonable_passwords_are_accepted(pw: str) -> None:
    assert password_problem(pw, username="inspector1", min_length=10) is None


@pytest.mark.parametrize("name", ["", "ab", "has space", "x" * 65, "a\nb"])
def test_bad_usernames(name: str) -> None:
    assert username_problem(name)


def test_good_username() -> None:
    assert username_problem("io.chennai-01") is None
