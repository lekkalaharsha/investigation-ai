"""M0.8 - only allow-listed, harmless values reach the log."""

import json
import logging
import re
from pathlib import Path

import pytest

from app.core.log_policy import EVENTS, REDACTED, clean_event

PHONE = "6000123456"


def test_allowed_ids_counts_and_durations_pass() -> None:
    e = {
        "event": "app_started",
        "level": "info",
        "rows": 3000,
        "duration_ms": 12.5,
        "user_id": "3f2b8c1e-5a54-4d0e-9f43-0a1b2c3d4e5f",
    }
    assert clean_event(e) == e


def test_unknown_field_is_dropped_but_its_presence_is_counted() -> None:
    out = clean_event({"event": "app_started", "question": f"who called {PHONE}?"})
    assert out == {"event": "app_started", "dropped_fields": 1}


@pytest.mark.parametrize("value", [PHONE, f"+91{PHONE}", int(PHONE), "Ravi TestData", [PHONE], {"a": PHONE}])
def test_case_values_in_allowed_fields_are_redacted(value: object) -> None:
    for field in ("rows", "level", "user_id", "duration_ms"):
        assert clean_event({field: value})[field] == REDACTED


def test_free_text_event_is_replaced() -> None:
    assert clean_event({"event": f"called {PHONE}"})["event"] == REDACTED


def test_every_logging_route_is_filtered(tmp_path: Path) -> None:
    from app.logging_setup import configure_logging, get_logger, shutdown_logging

    log_file = configure_logging(tmp_path)
    try:
        get_logger().info("app_started", rows=1, narration=f"UPI {PHONE}")
        logging.getLogger("some.library").error("bad value %s", PHONE)
        logging.getLogger("other").warning(f"inline {PHONE}")
        try:
            raise ValueError(f"cannot parse {PHONE}")
        except ValueError:
            get_logger().exception("import_failed")
            logging.getLogger("uvicorn.error").exception(f"boom {PHONE}")
    finally:
        shutdown_logging()
    text = log_file.read_text(encoding="utf-8")
    assert PHONE not in text
    lines = [json.loads(x) for x in text.splitlines()]
    assert len(lines) == 5
    assert lines[3]["error_type"] == "ValueError"
    assert lines[1]["logger"] == "some.library"


@pytest.mark.parametrize("field", ["event", "level"])
def test_a_word_that_is_not_on_the_list_is_redacted(field: str) -> None:
    """A suspect's name looks just like a token."""
    assert clean_event({field: "ravi"})[field] == REDACTED


def test_every_event_the_app_logs_is_on_the_list() -> None:
    app = Path(__file__).resolve().parents[1] / "app"
    call = re.compile(r'\blog\.(?:info|warning|error|exception)\(\s*"(\w+)"')
    used = {
        name
        for p in app.rglob("*.py")
        if p.name != "logging_setup.py"
        for name in call.findall(p.read_text("utf-8"))
    }
    assert used and used <= EVENTS
