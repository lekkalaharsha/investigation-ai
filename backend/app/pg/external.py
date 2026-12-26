"""A PostgreSQL 16 server that is already running (Linux evaluation and tests, e.g. on Colab).

The desktop app always uses its own bundled server (manager.py)."""

import secrets
import tempfile
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql

from app.pg.manager import APP, AUDIT, DATABASE, OWNER, ROLES, SUPER, EmbeddedPostgres

_MARK = "investigationai-evaluation"


class ExternalPostgres(EmbeddedPostgres):
    def __init__(self, host: str, port: int, super_user: str, super_password: str) -> None:
        if host not in ("127.0.0.1", "localhost"):
            raise ValueError("the database must be on this computer")
        super().__init__(Path(tempfile.mkdtemp(prefix="iai-pg-")), Path(tempfile.gettempdir()))
        self.port = port
        self._super = (host, super_user, super_password)
        self._passwords = {r: secrets.token_urlsafe(32) for r in ROLES}

    def conninfo(self, role: str) -> dict[str, Any]:
        info = super().conninfo(role) | {"dbname": DATABASE if role != SUPER else "postgres"}
        if role == SUPER:
            info["host"], info["user"], info["password"] = self._super
        return info

    def start(self) -> None:
        """A fresh database and roles for each run. Only ever removes a database an earlier run made."""
        with psycopg.connect(**self.conninfo(SUPER), autocommit=True) as c:
            found = c.execute(
                "SELECT shobj_description(oid, 'pg_database') FROM pg_database WHERE datname = %s",
                (DATABASE,),
            ).fetchone()
            if found and found[0] != _MARK:
                raise ValueError(f"database {DATABASE!r} was not made by an evaluation run; not touching it")
            if found:
                c.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(DATABASE)))
                for role in (APP, AUDIT, OWNER):
                    c.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role)))
        self._prepare_roles()
        with psycopg.connect(**self.conninfo(SUPER), autocommit=True) as c:
            c.execute(
                sql.SQL("COMMENT ON DATABASE {} IS {}").format(sql.Identifier(DATABASE), sql.Literal(_MARK))
            )

    def stop(self) -> None:
        pass
