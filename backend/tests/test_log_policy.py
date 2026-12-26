"""M0.8 - only allow-listed, harmless values reach the log."""

import json
import logging
from pathlib import Path

import pytest

from app.core.log_policy import REDACTED, clean_event

PHONE = "6000123456"


def test_allowed_ids_counts_and_durations_pass() -> None:
    e = {
        "event": "parse_done",
        "level": "info",
        "rows": 3000,
        "duration_ms": 12.5,
        "user_id": "3f2b8c1e-5a54-4d0e-9f43-0a1b2c3d4e5f",
    }
    assert clean_event(e) == e


def test_unknown_field_is_dropped_but_its_presence_is_counted() -> None:
    out = clean_event({"event": "chat", "question": f"who called {PHONE}?"})
    assert out == {"event": "chat", "dropped_fields": 1}


@pytest.mark.parametrize("value", [PHONE, f"+91{PHONE}", int(PHONE), "Ravi TestData", [PHONE], {"a": PHONE}])
def test_case_values_in_allowed_fields_are_redacted(value: object) -> None:
    for field in ("rows", "action", "user_id", "duration_ms"):
        assert clean_event({"event": "x", field: value})[field] == REDACTED


def test_free_text_event_is_replaced() -> None:
    assert clean_event({"event": f"called {PHONE}"})["event"] == REDACTED


def test_every_logging_route_is_filtered(tmp_path: Path) -> None:
    from app.logging_setup import configure_logging, get_logger, shutdown_logging

    log_file = configure_logging(tmp_path)
    try:
        get_logger().info("row_read", rows=1, narration=f"UPI {PHONE}")
        logging.getLogger("some.library").error("bad value %s", PHONE)
        logging.getLogger("other").warning(f"inline {PHONE}")
        try:
            raise ValueError(f"cannot parse {PHONE}")
        except ValueError:
            get_logger().exception("parse_failed")
            logging.getLogger("uvicorn.error").exception(f"boom {PHONE}")
    finally:
        shutdown_logging()
    text = log_file.read_text(encoding="utf-8")
    assert PHONE not in text
    lines = [json.loads(x) for x in text.splitlines()]
    assert len(lines) == 5
    assert lines[3]["error_type"] == "ValueError"
    assert lines[1]["logger"] == "some.library"
