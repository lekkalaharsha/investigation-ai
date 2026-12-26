"""Runs the bundled PostgreSQL 16 as a child process on 127.0.0.1 (FR-14.1)."""

import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import psutil
import psycopg
from psycopg import sql

from app.logging_setup import get_logger
from app.pg.secrets import SecretStore

SUPER, OWNER, APP, AUDIT = "app_super", "app_owner", "app_rw", "app_audit"
ROLES = (SUPER, OWNER, APP, AUDIT)
DATABASE = "investigation"
HOST = "127.0.0.1"

# Given on the command line, so an edited postgresql.conf cannot loosen them. The log settings matter:
# PostgreSQL error messages quote the offending value, which could be a phone or account number.
_SETTINGS = {
    "listen_addresses": HOST,
    "password_encryption": "scram-sha-256",
    "logging_collector": "off",
    "log_min_messages": "fatal",
    "log_min_error_statement": "panic",
    "log_error_verbosity": "terse",
    "log_statement": "none",
    "log_min_duration_statement": "-1",
    "log_parameter_max_length": "0",
    "log_parameter_max_length_on_error": "0",
    "max_connections": "40",
}
_HBA = f"# Managed by InvestigationAI\nhost all all {HOST}/32 scram-sha-256\n"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
log = get_logger()


class PostgresError(RuntimeError):
    """The database could not be prepared or started."""


class EmbeddedPostgres:
    def __init__(self, data_root: Path, bin_dir: Path) -> None:
        data_root.mkdir(parents=True, exist_ok=True)
        data_root = _plain_path(data_root)
        self._root = data_root
        self._bin = _plain_path(bin_dir)
        self._data = data_root / "pgdata"
        self._store = SecretStore(data_root / "secrets.bin")
        self._passwords: dict[str, str] = {}
        self.log_file = data_root / "logs" / "postgres.log"
        self.port = 0
        self.pid = 0

    # -- life cycle ---------------------------------------------------------------------------------

    def start(self) -> None:
        began = time.monotonic()
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        self._load_passwords()
        if not self._data.exists():
            self._initialise()
        self._stop_left_over()
        (self._data / "pg_hba.conf").write_text(_HBA, encoding="ascii")
        self._launch()
        try:
            self._prepare_roles()
            if not self.is_healthy():
                raise PostgresError("the database started but does not answer")
        except BaseException:
            self.stop()
            raise
        log.info("postgres_started", port=self.port, duration_ms=round((time.monotonic() - began) * 1000))

    def stop(self) -> None:
        for mode in ("fast", "immediate"):
            if self._pg_ctl("stop", "-m", mode, "-w", "-t", "30") == 0 or not self._running():
                return
        raise PostgresError("the database did not stop")

    def is_healthy(self) -> bool:
        try:
            with psycopg.connect(**self.conninfo(APP)) as c:
                return c.execute("SELECT 1").fetchone() == (1,)
        except psycopg.Error:
            return False

    def conninfo(self, role: str) -> dict[str, Any]:
        """Arguments for psycopg, all explicit so PG* environment variables have no effect."""
        return {
            "host": HOST,
            "port": self.port,
            "dbname": "postgres" if role == SUPER else DATABASE,
            "user": role,
            "password": self._passwords[role],
            "sslmode": "disable",
            "connect_timeout": 10,
            "options": "-c timezone=UTC",
        }

    # -- first run ----------------------------------------------------------------------------------

    def _load_passwords(self) -> None:
        if self._store.exists():
            try:
                self._passwords = self._store.load()
            except (OSError, ValueError) as e:
                raise PostgresError("the database secrets file cannot be read by this Windows account") from e
        elif self._data.exists():
            # Never start over here: the existing database holds case records.
            raise PostgresError("the database secrets file is missing; restore it from a backup")
        else:
            self._passwords = {r: secrets.token_urlsafe(32) for r in ROLES}
            self._store.save(self._passwords)

    def _initialise(self) -> None:
        """Build in a side folder and rename, so an interrupted first run is simply repeated."""
        building = self._root / "pgdata.init"
        pwfile = self._root / "initdb.pwfile"
        if building.exists():
            shutil.rmtree(building)
        try:
            pwfile.write_text(self._passwords[SUPER], encoding="ascii")
            code = self._run(
                "initdb", "-D", str(building), "-U", SUPER, "--pwfile", str(pwfile), "--auth=scram-sha-256",
                "--encoding=UTF8", "--locale=C", "--locale-provider=icu", "--icu-locale=und",
            )  # fmt: skip
        finally:
            pwfile.unlink(missing_ok=True)
        if code != 0:
            raise PostgresError(f"initdb failed (exit code {code})")
        building.replace(self._data)
        log.info("postgres_initialised")

    def _prepare_roles(self) -> None:
        with psycopg.connect(**self.conninfo(SUPER), autocommit=True) as c:
            have = {r[0] for r in c.execute("SELECT rolname FROM pg_roles")}
            for role in (OWNER, APP, AUDIT):
                if role not in have:
                    # Send only the SCRAM verifier, never the password itself.
                    verifier = c.pgconn.encrypt_password(
                        self._passwords[role].encode(), role.encode(), b"scram-sha-256"
                    ).decode()
                    c.execute(
                        sql.SQL(
                            "CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD {}"
                        ).format(sql.Identifier(role), sql.Literal(verifier))
                    )
            if not c.execute("SELECT 1 FROM pg_database WHERE datname = %s", (DATABASE,)).fetchone():
                c.execute(
                    sql.SQL("CREATE DATABASE {} OWNER {}").format(*map(sql.Identifier, (DATABASE, OWNER)))
                )
            for db in (DATABASE, "postgres", "template1"):
                c.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(db)))
            c.execute(
                sql.SQL("GRANT CONNECT ON DATABASE {} TO {}, {}").format(
                    *map(sql.Identifier, (DATABASE, APP, AUDIT))
                )
            )

    # -- processes ----------------------------------------------------------------------------------

    def _launch(self) -> None:
        for attempt in range(1, 6):
            self.port = _free_port()
            options = " ".join([f"-p {self.port}", *(f"-c {k}={v}" for k, v in _SETTINGS.items())])
            if self._pg_ctl("start", "-w", "-t", "60", "-l", str(self.log_file), "-o", options) == 0:
                self.pid = self._recorded_pid()
                return
            # The port was taken in between, or helpers of a killed server are still closing.
            log.warning("postgres_start_retry", attempt=attempt)
            time.sleep(1)
        raise PostgresError("the database did not start; see logs/postgres.log")

    def _stop_left_over(self) -> None:
        """After a crash of the app its PostgreSQL may still run, or leave a pid file behind."""
        pid_file = self._data / "postmaster.pid"
        if not pid_file.exists():
            return
        if self._running():
            log.warning("postgres_left_over_stopped")
            self.stop()
        else:
            pid_file.unlink(missing_ok=True)

    def _recorded_pid(self) -> int:
        try:
            return int(
                (self._data / "postmaster.pid").read_text(encoding="utf-8", errors="replace").split("\n")[0]
            )
        except (OSError, ValueError):
            return 0

    def _running(self) -> bool:
        """True only when the recorded process really is our PostgreSQL; Windows reuses process ids."""
        try:
            return Path(psutil.Process(self._recorded_pid()).exe()).parent.samefile(self._bin)
        except (psutil.Error, OSError):
            return False

    def _pg_ctl(self, *args: str) -> int:
        return self._run("pg_ctl", *args, "-D", str(self._data))

    def _run(self, program: str, *args: str) -> int:
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PG")}
        # No pipes: PostgreSQL would inherit them and the call would never return.
        return subprocess.run(  # noqa: S603 - fixed program, no shell
            [str(self._bin / program), *args],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=_NO_WINDOW,
            timeout=180,
            check=False,
        ).returncode


def _plain_path(folder: Path) -> Path:
    """PostgreSQL's Windows tools cannot open e.g. a Tamil user folder, so use its 8.3 short name."""
    if str(folder).isascii() or sys.platform != "win32":
        return folder
    import ctypes

    buffer = ctypes.create_unicode_buffer(32768)
    ctypes.windll.kernel32.GetShortPathNameW(str(folder), buffer, len(buffer))
    if not buffer.value or not buffer.value.isascii():
        raise PostgresError("the data folder needs a path in plain English letters on this computer")
    return Path(buffer.value)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind((HOST, 0))
        port: int = s.getsockname()[1]
        return port
