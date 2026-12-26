"""Starts and stops everything the window needs, in order: lock, logs, database, API."""

import platform
import secrets
import socket
import threading
import time
from pathlib import Path

import uvicorn

from app.api.app import create_app
from app.config import RESOURCE_ROOT, UI_DIR, load_settings, pg_bin_dir
from app.db import Database
from app.llm.host import ModelHost, llama_binary
from app.logging_setup import configure_logging, get_logger, shutdown_logging
from app.netguard import block_outbound
from app.pg.lock import InstanceLock
from app.pg.manager import EmbeddedPostgres
from app.services.audit import AuditLog
from app.services.auth import AuthService
from app.services.cases import CaseService
from app.services.chat import ChatService
from app.services.documents import DocumentService
from app.services.imports import ImportService

log = get_logger()


class Runtime:
    def __init__(self, data_root: Path, ui_dir: Path = UI_DIR) -> None:
        self._data_root = data_root
        self._ui_dir = ui_dir
        self._lock = InstanceLock(data_root)
        self._pg: EmbeddedPostgres | None = None
        self._db: Database | None = None
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None
        self._imports: ImportService | None = None
        self._model_host: ModelHost | None = None
        self._worker: threading.Thread | None = None
        self._stop_worker = threading.Event()
        self.launch_token = secrets.token_urlsafe(32)
        self.port = 0

    @property
    def origin(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> None:
        block_outbound()
        settings = load_settings()
        self._lock.acquire()
        try:
            began = time.monotonic()
            configure_logging(self._data_root / "logs")
            pg = EmbeddedPostgres(self._data_root, pg_bin_dir())
            self._pg = pg  # before start(), so that stop() can clean up a start that fails
            pg.start()
            self._db = Database(pg)
            self._db.migrate()
            computer = platform.node() or "unknown"
            audit = AuditLog(
                self._db.audit, head_file=self._data_root / "audit_head.json", computer_name=computer
            )
            auth = AuthService(self._db.app, audit, settings.app, computer_name=computer)
            auth.end_open_sessions()
            cases = CaseService(self._db.app, audit, self._data_root)
            self._imports = ImportService(self._db.app, audit, self._data_root)
            assert self._imports
            host = self._model_host = ModelHost(self._data_root / "models", llama_binary(RESOURCE_ROOT))
            host.start()
            chat = ChatService(
                self._db.app, audit, cases, settings.analysis, model=lambda: (host.model, host.release)
            )
            documents = DocumentService(
                self._db.app, audit, cases, settings.analysis, self._data_root / "documents",
                release=lambda: host.release,
            )  # fmt: skip
            self._serve(auth, audit, cases, settings.app.server.host, chat, documents)
            self._stop_worker.clear()
            self._worker = threading.Thread(target=self._work, name="imports", daemon=True)
            self._worker.start()
            audit.append("app_started")
            log.info("app_started", port=self.port, duration_ms=round((time.monotonic() - began) * 1000))
        except BaseException:
            log.exception("app_start_failed")
            self.stop()
            raise

    def _work(self) -> None:
        """Imports what officers confirmed, also what was left unfinished at the last close."""
        assert self._imports
        while not self._stop_worker.wait(1.0):
            try:
                self._imports.run_pending()
            except Exception:  # the worker must outlive one bad job
                log.exception("import_failed")

    def _serve(
        self,
        auth: AuthService,
        audit: AuditLog,
        cases: CaseService,
        host: str,
        chat: ChatService,
        documents: DocumentService,
    ) -> None:
        # Bind first and hand the open socket over, so no other program can take the port in between.
        listener = socket.socket()
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind((host, 0))
        self.port = listener.getsockname()[1]
        assert self._imports
        api = create_app(
            auth=auth,
            audit=audit,
            cases=cases,
            imports=self._imports,
            chat=chat,
            documents=documents,
            engine=chat.engine,
            model_host=self._model_host,
            port=self.port,
            launch_token=self.launch_token,
            ui_dir=self._ui_dir,
        )
        config = uvicorn.Config(
            api,
            log_config=None,
            access_log=False,
            server_header=False,
            proxy_headers=False,  # X-Forwarded-For must not be able to change who is calling
            ws="none",
            lifespan="off",
            timeout_graceful_shutdown=5,
        )
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, args=([listener],), daemon=True)
        self._thread.start()
        deadline = time.monotonic() + 20
        while not self._server.started:
            if time.monotonic() > deadline or not self._thread.is_alive():
                raise RuntimeError("the local API did not start")
            time.sleep(0.02)

    def stop(self) -> None:
        """Safe to call at any point, also after a failed start."""
        try:
            if self._server and self._thread:
                self._server.should_exit = True
                self._thread.join(10)
            self._stop_worker.set()
            if self._imports:
                self._imports.stop()
            if self._worker:
                self._worker.join(10)
            if self._model_host:
                self._model_host.stop()
            if self._db:
                self._db.close()
            if self._pg:
                self._pg.stop()
            log.info("app_stopped")
        except Exception:
            log.exception("app_stop_failed")
        finally:
            self._server = self._thread = self._db = self._pg = self._imports = self._worker = None
            shutdown_logging()
            self._lock.release()
