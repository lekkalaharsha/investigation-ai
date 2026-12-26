"""Database connections. The app works as app_rw; only the audit log is written as app_audit."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import URL, Engine, create_engine

from app.pg.manager import APP, AUDIT, OWNER, EmbeddedPostgres

_MIGRATIONS = Path(__file__).parent / "migrations"


class Database:
    def __init__(self, pg: EmbeddedPostgres) -> None:
        self._pg = pg
        self.app = self._engine(APP)
        self.audit = self._engine(AUDIT)

    def _engine(self, role: str) -> Engine:
        info = self._pg.conninfo(role)
        url = URL.create(
            "postgresql+psycopg", info["user"], info["password"], info["host"], info["port"], info["dbname"]
        )
        extra = {k: info[k] for k in ("sslmode", "connect_timeout", "options")}
        # hide_parameters keeps values out of exception texts
        return create_engine(url, connect_args=extra, hide_parameters=True, pool_size=5, pool_pre_ping=True)

    def migrate(self) -> None:
        """Bring the schema up to date, as the owner role that the running app never uses."""
        owner = self._engine(OWNER)
        try:
            with owner.begin() as connection:
                config = Config()
                config.set_main_option("script_location", str(_MIGRATIONS).replace("%", "%%"))
                config.attributes["connection"] = connection
                command.upgrade(config, "head")
        finally:
            owner.dispose()

    def close(self) -> None:
        self.app.dispose()
        self.audit.dispose()
