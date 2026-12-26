"""One log file, one filter. Library messages are reduced to who logged and what kind of error it was."""

import json
import logging
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from app.core.log_policy import clean_event

_FIELDS = "iai_fields"


class _SafeFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname.lower(),
        }
        ours = getattr(record, _FIELDS, None)
        if ours is not None:
            entry |= {"event": record.msg, **ours}
        else:
            # The text of a library message may quote a value, so it is never written.
            entry |= {"event": "library_message", "logger": record.name}
        if record.exc_info and record.exc_info[0]:
            entry["error_type"] = record.exc_info[0].__name__
            tb = record.exc_info[2]
            while tb and tb.tb_next:
                tb = tb.tb_next
            if tb:
                entry["where"] = f"{Path(tb.tb_frame.f_code.co_filename).name}:{tb.tb_lineno}"
        return json.dumps(clean_event(entry))


class SafeLogger:
    """log.info("parse_done", rows=3000) - anything not allow-listed is dropped."""

    def __init__(self) -> None:
        self._log = logging.getLogger("app")

    def info(self, event: str, **fields: Any) -> None:
        self._log.info(event, extra={_FIELDS: fields})

    def warning(self, event: str, **fields: Any) -> None:
        self._log.warning(event, extra={_FIELDS: fields})

    def error(self, event: str, **fields: Any) -> None:
        self._log.error(event, extra={_FIELDS: fields})

    def exception(self, event: str, **fields: Any) -> None:
        self._log.error(event, exc_info=True, extra={_FIELDS: fields})


def get_logger() -> SafeLogger:
    return SafeLogger()


def configure_logging(log_dir: Path) -> Path:
    shutdown_logging()
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / "app.log"
    handler = RotatingFileHandler(path, maxBytes=5_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(_SafeFormatter())
    handler.set_name("iai")
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    logging.raiseExceptions = False  # a logging failure would otherwise print the message to stderr
    return path


def shutdown_logging() -> None:
    root = logging.getLogger()
    for h in [h for h in root.handlers if h.get_name() == "iai"]:
        root.removeHandler(h)
        h.close()
