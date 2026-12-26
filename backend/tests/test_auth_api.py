"""M0.5 - login, lockout, idle lock and first-run setup through the real API (FR-1.1-1.4)."""

import pytest
from conftest import ADMIN, OFFICER, Clock, login
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import load_settings
from app.db import Database
from app.services.audit import AuditLog
from app.services.auth import AuthService

WRONG = "not the right phrase"
Headers = dict[str, str]


def actions(audit: AuditLog) -> list[str]:
    return [r.action for r in reversed(audit.page())]


def try_login(client: TestClient, name: str, password: str) -> tuple[int, str]:
    r = client.post("/api/auth/login", json={"username": name, "password": password})
    return r.status_code, r.json().get("error", "")


def test_setup_works_once_and_only_without_users(client: TestClient) -> None:
    assert client.get("/api/setup").json() == {"needed": True}
    body = {"username": ADMIN[0], "password": ADMIN[1]}
    assert client.post("/api/setup/admin", json=body).status_code == 201
    assert client.get("/api/setup").json() == {"needed": False}
    again = client.post("/api/setup/admin", json={**body, "username": "intruder"})
    assert (again.status_code, again.json()) == (409, {"error": "setup_already_done"})


def test_weak_password_is_refused(client: TestClient) -> None:
    r = client.post("/api/setup/admin", json={"username": "admin.one", "password": "short"})
    assert (r.status_code, r.json()) == (422, {"error": "password_too_short"})


def test_password_is_stored_as_argon2(client: TestClient, admin: Headers, db: Database) -> None:
    with db.app.connect() as c:
        stored = c.execute(text("SELECT password_hash FROM users")).scalar_one()
    assert stored.startswith("$argon2id$")
    assert ADMIN[1] not in stored


def test_session_token_is_not_stored(client: TestClient, admin: Headers, db: Database) -> None:
    with db.app.connect() as c:
        assert admin["X-Session"] not in str(c.execute(text("SELECT * FROM sessions")).all())


def test_wrong_password_and_unknown_user_look_the_same(client: TestClient, admin: Headers) -> None:
    assert (
        try_login(client, ADMIN[0], WRONG)
        == try_login(client, "nobody.here", WRONG)
        == (401, "invalid_credentials")
    )


def test_username_ignores_case(client: TestClient, admin: Headers) -> None:
    assert login(client, ADMIN[0].upper(), ADMIN[1])


def test_five_failures_lock_the_account_for_15_minutes(
    client: TestClient, admin: Headers, clock: Clock
) -> None:
    for _ in range(4):
        assert try_login(client, ADMIN[0], WRONG) == (401, "invalid_credentials")
    assert try_login(client, ADMIN[0], WRONG) == (423, "account_locked")
    assert try_login(client, ADMIN[0], ADMIN[1]) == (423, "account_locked")
    clock.advance(minutes=15)
    login(client, *ADMIN)


def test_success_resets_the_failure_count(client: TestClient, admin: Headers) -> None:
    for _ in range(2):
        for _ in range(4):
            try_login(client, ADMIN[0], WRONG)
        login(client, *ADMIN)


def test_admin_can_reset_a_lockout(client: TestClient, admin: Headers, officer: Headers) -> None:
    for _ in range(5):
        try_login(client, OFFICER[0], WRONG)
    users = client.get("/api/admin/users", headers=admin).json()
    (io,) = [u for u in users if u["username"] == OFFICER[0]]
    assert io["locked_out"] is True
    assert client.post(f"/api/admin/users/{io['id']}/reset-lockout", headers=admin).status_code == 204
    login(client, *OFFICER)


def test_idle_session_locks_and_needs_the_password(
    client: TestClient, officer: Headers, clock: Clock
) -> None:
    clock.advance(minutes=29, seconds=59)
    assert client.post("/api/auth/activity", headers=officer).status_code == 204
    clock.advance(minutes=30)
    r = client.post("/api/auth/activity", headers=officer)
    assert (r.status_code, r.json()) == (423, {"error": "session_locked"})
    # going back to work does not unlock it
    assert client.post("/api/auth/activity", headers=officer).status_code == 423
    assert client.post("/api/auth/unlock", headers=officer, json={"password": WRONG}).status_code == 401
    assert client.post("/api/auth/activity", headers=officer).status_code == 423
    assert client.post("/api/auth/unlock", headers=officer, json={"password": OFFICER[1]}).status_code == 204
    assert client.post("/api/auth/activity", headers=officer).status_code == 204


def test_idle_time_comes_from_the_config(db: Database, audit: AuditLog, clock: Clock) -> None:
    config = load_settings().app.model_copy(update={"session_timeout_minutes": 5})
    auth = AuthService(db.app, audit, config, clock=clock)
    auth.create_first_admin(*ADMIN)
    token = auth.login(*ADMIN)[0]
    clock.advance(minutes=4, seconds=59)
    assert auth.authenticate(token, touch=False).locked is False
    clock.advance(seconds=1)
    assert auth.authenticate(token, touch=False).locked is True


def test_checking_the_session_does_not_keep_it_awake(
    client: TestClient, officer: Headers, clock: Clock
) -> None:
    for _ in range(30):
        assert client.get("/api/auth/session", headers=officer).json()["locked"] is False
        clock.advance(minutes=1)
    assert client.get("/api/auth/session", headers=officer).json()["locked"] is True


def test_unlock_failures_count_towards_lockout(client: TestClient, officer: Headers) -> None:
    assert client.post("/api/auth/lock", headers=officer).status_code == 204
    codes = [
        client.post("/api/auth/unlock", headers=officer, json={"password": WRONG}).status_code
        for _ in range(5)
    ]
    assert codes == [401, 401, 401, 401, 423]
    assert client.post("/api/auth/unlock", headers=officer, json={"password": OFFICER[1]}).status_code == 423


def test_logout_ends_the_session(client: TestClient, officer: Headers) -> None:
    assert client.post("/api/auth/logout", headers=officer).status_code == 204
    r = client.get("/api/auth/session", headers=officer)
    assert (r.status_code, r.json()) == (401, {"error": "not_logged_in"})


def test_every_security_event_is_audited(client: TestClient, officer: Headers, audit: AuditLog) -> None:
    try_login(client, "nobody.here", WRONG)
    client.post("/api/auth/lock", headers=officer)
    client.post("/api/auth/unlock", headers=officer, json={"password": OFFICER[1]})
    client.post("/api/auth/logout", headers=officer)
    assert actions(audit) == [
        "admin_created", "login_ok", "user_created", "login_ok",
        "login_failed", "session_locked", "session_unlocked", "logout",
    ]  # fmt: skip
    assert audit.verify().ok
    assert "nobody" not in str(audit.page())


def test_nothing_happens_when_it_cannot_be_audited(
    client: TestClient, admin: Headers, audit: AuditLog, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*a: object, **k: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(audit, "append", broken)
    r = client.post("/api/auth/login", json={"username": ADMIN[0], "password": ADMIN[1]})
    assert (r.status_code, r.json()) == (500, {"error": "internal_error"})
    new = {"username": "ghost.user", "password": "a long ghost phrase", "role": "io"}
    assert client.post("/api/admin/users", headers=admin, json=new).status_code == 500
    monkeypatch.undo()
    assert len(client.get("/api/admin/users", headers=admin).json()) == 1
