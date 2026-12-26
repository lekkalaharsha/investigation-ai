"""A PostgreSQL 16 server that is already running (Linux evaluation and tests, e.g. on Colab).

The desktop app always uses its own bundled server (manager.py)."""

import secrets
import tempfile
from pathlib import Path
from typing import Any

from app.pg.manager import DATABASE, ROLES, SUPER, EmbeddedPostgres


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
        """Creates the app's roles and database. Meant for a fresh, disposable server."""
        self._prepare_roles()

    def stop(self) -> None:
        pass
