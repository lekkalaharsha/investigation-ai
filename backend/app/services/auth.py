"""Accounts, login, lockout and idle lock (FR-1). Every change is audited before it is committed."""

import hashlib
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import IntegrityError

from app.core.auth_policy import after_failure, is_idle, is_locked_out, password_problem, username_problem
from app.core.config import AppConfig
from app.core.errors import AppError as AuthError
from app.services.audit import AuditLog

_SETUP_LOCK = 7_201_301


@dataclass(frozen=True)
class Principal:
    session_id: str
    user_id: str
    username: str
    role: str
    locked: bool


class AuthService:
    def __init__(
        self,
        engine: Engine,
        audit: AuditLog,
        config: AppConfig,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        computer_name: str = "",
    ) -> None:
        self._engine = engine
        self._audit = audit
        self._rules = config.auth
        self.idle_limit = timedelta(minutes=config.session_timeout_minutes)
        self._clock = clock
        self._computer = computer_name
        self._hasher = PasswordHasher()
        self._decoy = self._hasher.hash(secrets.token_urlsafe(16))

    # -- accounts -----------------------------------------------------------------------------------

    def setup_needed(self) -> bool:
        with self._engine.connect() as c:
            return not c.execute(text("SELECT EXISTS (SELECT 1 FROM users)")).scalar_one()

    def create_first_admin(self, username: str, password: str) -> None:
        with self._engine.begin() as c:
            c.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _SETUP_LOCK})
            if c.execute(text("SELECT EXISTS (SELECT 1 FROM users)")).scalar_one():
                raise AuthError(409, "setup_already_done")
            user_id = self._insert_user(c, username, password, "admin")
            self._audit.append("admin_created", user_id=user_id)

    def create_user(self, by: Principal, username: str, password: str, role: str) -> str:
        with self._engine.begin() as c:
            user_id = self._insert_user(c, username, password, role)
            self._audit.append("user_created", user_id=by.user_id, source_ref=user_id, payload={"role": role})
            return user_id

    def _insert_user(self, c: Connection, username: str, password: str, role: str) -> str:
        problem = username_problem(username) or password_problem(
            password, username=username, min_length=self._rules.min_password_length
        )
        if problem:
            raise AuthError(422, problem)
        try:
            user_id: str = c.execute(
                text(
                    "INSERT INTO users (username, password_hash, role) VALUES (:u, :h, CAST(:r AS user_role))"
                    " RETURNING id::text"
                ),
                {"u": username, "h": self._hasher.hash(password), "r": role},
            ).scalar_one()
        except IntegrityError as e:
            raise AuthError(409, "username_taken") from e
        return user_id

    def change_password(self, who: Principal, current: str, new: str) -> None:
        """Own password only. An admin sets an officer's first one and must not stay able to use it."""
        error: AuthError | None
        with self._engine.begin() as c:
            user = (
                c.execute(
                    text(
                        "SELECT id::text, password_hash, failed_logins, locked_until FROM users"
                        " WHERE id = CAST(:u AS uuid) FOR UPDATE"
                    ),
                    {"u": who.user_id},
                )
                .mappings()
                .one()
            )
            error = self._check_password(c, user, current, "password_change_failed")
            if error is None:
                problem = password_problem(
                    new, username=who.username, min_length=self._rules.min_password_length
                )
                if problem:
                    raise AuthError(422, problem)
                c.execute(
                    text(
                        "UPDATE users SET password_hash = :h, updated_at = now() WHERE id = CAST(:u AS uuid)"
                    ),
                    {"h": self._hasher.hash(new), "u": who.user_id},
                )
                self._audit.append("password_changed", user_id=who.user_id)
        if error:
            raise error

    def list_users(self) -> list[dict[str, Any]]:
        with self._engine.connect() as c:
            rows = c.execute(
                text(
                    "SELECT id::text, username, role::text, active, locked_until, last_login"
                    " FROM users ORDER BY username"
                )
            ).mappings()
            now = self._clock()
            return [
                {
                    "id": r["id"],
                    "username": r["username"],
                    "role": r["role"],
                    "active": r["active"],
                    "locked_out": is_locked_out(r["locked_until"], now),
                    "last_login": r["last_login"],
                }
                for r in rows
            ]

    def reset_lockout(self, by: Principal, user_id: str) -> None:
        with self._engine.begin() as c:
            changed = c.execute(
                text(
                    "UPDATE users SET failed_logins = 0, locked_until = NULL, updated_at = now()"
                    " WHERE id = CAST(:id AS uuid)"
                ),
                {"id": user_id},
            ).rowcount
            if not changed:
                raise AuthError(404, "user_not_found")
            self._audit.append("lockout_reset", user_id=by.user_id, source_ref=user_id)

    # -- login --------------------------------------------------------------------------------------

    def login(self, username: str, password: str) -> tuple[str, Principal]:
        error: AuthError | None = None
        with self._engine.begin() as c:
            user = (
                c.execute(
                    text(
                        "SELECT id::text, username, role::text, password_hash, failed_logins, locked_until"
                        " FROM users WHERE lower(username) = lower(:u) AND active FOR UPDATE"
                    ),
                    {"u": username},
                )
                .mappings()
                .first()
            )
            if user is None:
                self._password_ok(self._decoy, password)  # take as long as for a real account
                self._audit.append("login_failed", payload={"known_user": False})
                error = AuthError(401, "invalid_credentials")
            else:
                error = self._check_password(c, user, password, "login_failed")
            if error is None and user is not None:
                now = self._clock()
                token = secrets.token_urlsafe(32)
                c.execute(
                    text(
                        "UPDATE sessions SET ended_at = :n"
                        " WHERE user_id = CAST(:u AS uuid) AND ended_at IS NULL"
                    ),
                    {"n": now, "u": user["id"]},
                )
                session_id = c.execute(
                    text(
                        "INSERT INTO sessions (user_id, token_hash, computer_name, started_at, last_seen_at)"
                        " VALUES (CAST(:u AS uuid), :t, :pc, :n, :n) RETURNING id::text"
                    ),
                    {"u": user["id"], "t": _digest(token), "pc": self._computer, "n": now},
                ).scalar_one()
                c.execute(
                    text("UPDATE users SET last_login = :n, updated_at = now() WHERE id = CAST(:u AS uuid)"),
                    {"n": now, "u": user["id"]},
                )
                self._audit.append("login_ok", user_id=user["id"])
                return token, Principal(session_id, user["id"], user["username"], user["role"], False)
        # Raised only now, so the failure count above is saved.
        raise error or AuthError(401, "invalid_credentials")

    def _password_ok(self, stored: str, password: str) -> bool:
        try:
            return self._hasher.verify(stored, password)
        except (VerificationError, InvalidHashError):
            return False

    def _check_password(self, c: Connection, user: Any, password: str, failure: str) -> AuthError | None:
        """Shared by login and unlock, so failures in either count towards the lockout."""
        now = self._clock()
        if is_locked_out(user["locked_until"], now):
            self._audit.append(failure, user_id=user["id"], payload={"known_user": True, "locked_out": True})
            return AuthError(423, "account_locked")
        if self._password_ok(user["password_hash"], password):
            failures, until, error = 0, None, None
        else:
            failures, until = after_failure(
                user["failed_logins"],
                now,
                max_failures=self._rules.max_failed_logins,
                lockout=timedelta(minutes=self._rules.lockout_minutes),
            )
            error = AuthError(423, "account_locked") if until else AuthError(401, "invalid_credentials")
        c.execute(
            text(
                "UPDATE users SET failed_logins = :f, locked_until = :l, updated_at = now()"
                " WHERE id = CAST(:u AS uuid)"
            ),
            {"f": failures, "l": until, "u": user["id"]},
        )
        if error:
            self._audit.append(
                failure, user_id=user["id"], payload={"known_user": True, "locked_out": bool(until)}
            )
        return error

    # -- sessions -----------------------------------------------------------------------------------

    def authenticate(self, token: str, *, touch: bool) -> Principal:
        """Who is calling. Locks the session when it has been idle; `touch` counts as user activity."""
        with self._engine.begin() as c:
            s = (
                c.execute(
                    text(
                        "SELECT s.id::text, s.locked, s.last_seen_at, u.id::text AS user_id, u.username,"
                        " u.role::text FROM sessions s JOIN users u ON u.id = s.user_id"
                        " WHERE s.token_hash = :t AND s.ended_at IS NULL AND u.active FOR UPDATE OF s"
                    ),
                    {"t": _digest(token)},
                )
                .mappings()
                .first()
            )
            if s is None:
                raise AuthError(401, "not_logged_in")
            now = self._clock()
            locked = s["locked"]
            if not locked and is_idle(s["last_seen_at"], now, self.idle_limit):
                self._set_locked(c, s["id"], True)
                self._audit.append("session_locked", user_id=s["user_id"], payload={"reason": "idle"})
                locked = True
            elif not locked and touch:
                c.execute(
                    text("UPDATE sessions SET last_seen_at = :n WHERE id = CAST(:s AS uuid)"),
                    {"n": now, "s": s["id"]},
                )
            return Principal(s["id"], s["user_id"], s["username"], s["role"], locked)

    def lock(self, p: Principal) -> None:
        with self._engine.begin() as c:
            self._set_locked(c, p.session_id, True)
            self._audit.append("session_locked", user_id=p.user_id, payload={"reason": "manual"})

    def unlock(self, p: Principal, password: str) -> None:
        with self._engine.begin() as c:
            user = (
                c.execute(
                    text(
                        "SELECT id::text, password_hash, failed_logins, locked_until FROM users"
                        " WHERE id = CAST(:u AS uuid) FOR UPDATE"
                    ),
                    {"u": p.user_id},
                )
                .mappings()
                .one()
            )
            error = self._check_password(c, user, password, "unlock_failed")
            if error is None:
                self._set_locked(c, p.session_id, False)
                self._audit.append("session_unlocked", user_id=p.user_id)
        if error:
            raise error

    def logout(self, p: Principal) -> None:
        with self._engine.begin() as c:
            c.execute(
                text("UPDATE sessions SET ended_at = :n WHERE id = CAST(:s AS uuid)"),
                {"n": self._clock(), "s": p.session_id},
            )
            self._audit.append("logout", user_id=p.user_id)

    def end_open_sessions(self) -> None:
        """At start-up: sessions of an earlier run can never be used again."""
        with self._engine.begin() as c:
            c.execute(text("UPDATE sessions SET ended_at = :n WHERE ended_at IS NULL"), {"n": self._clock()})

    def _set_locked(self, c: Connection, session_id: str, locked: bool) -> None:
        c.execute(
            text(
                "UPDATE sessions SET locked = :l, last_seen_at = :n, updated_at = now()"
                " WHERE id = CAST(:s AS uuid)"
            ),
            {"l": locked, "n": self._clock(), "s": session_id},
        )


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
