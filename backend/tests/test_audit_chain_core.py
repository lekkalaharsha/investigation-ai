"""M0.6 - pure hash-chain logic."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.core.audit_chain import GENESIS, AuditRecord, check_payload, find_break, seal


def make(n: int) -> list[AuditRecord]:
    rows: list[AuditRecord] = []
    prev = GENESIS
    for i in range(n):
        r = seal(
            AuditRecord(
                seq=i * 2 + 1,  # gaps are normal: a rolled-back insert burns a sequence number
                ts=datetime(2026, 12, 28, 9, 0, i, 123456, tzinfo=UTC),
                user_id="3f2b8c1e-5a54-4d0e-9f43-0a1b2c3d4e5f",
                computer_name="PC-01",
                action="login_ok",
                case_id=None,
                source_ref=None,
                payload={"n": i},
                model_release_id=None,
                prev_hash=prev,
                hash="",
            )
        )
        rows.append(r)
        prev = r.hash
    return rows


def test_untouched_chain_verifies_even_with_sequence_gaps() -> None:
    assert find_break(make(5)) is None
    assert find_break([]) is None


@pytest.mark.parametrize(
    "change",
    [
        {"action": "login_failed"},
        {"computer_name": "PC-02"},
        {"payload": {"n": 99}},
        {"user_id": None},
        {"ts": datetime(2026, 12, 28, 9, 1, tzinfo=UTC)},
        {"seq": 4},
        {"model_release_id": "x"},
        {"source_ref": "f"},
    ],
)
def test_editing_any_field_is_detected(change: dict[str, object]) -> None:
    rows = make(5)
    rows[2] = replace(rows[2], **change)  # type: ignore[arg-type]
    assert find_break(rows) == rows[2].seq


def test_deleting_first_or_middle_row_is_detected() -> None:
    rows = make(5)
    assert find_break(rows[1:]) == rows[1].seq
    assert find_break(rows[:2] + rows[3:]) == rows[3].seq


def test_rehashing_one_edited_row_still_breaks_the_next() -> None:
    rows = make(5)
    rows[2] = seal(replace(rows[2], action="logout"))
    assert find_break(rows) == rows[3].seq


def test_hash_does_not_depend_on_timezone_or_key_order() -> None:
    r = make(1)[0]
    ist = timezone(timedelta(hours=5, minutes=30))
    a = seal(replace(r, payload={"a": 1, "b": 2}))
    b = seal(replace(r, payload={"b": 2, "a": 1}, ts=r.ts.astimezone(ist)))
    assert a.hash == b.hash


@pytest.mark.parametrize(
    "bad",
    [
        {"phone": "6000123456"},
        {"n": 6000123456},
        {"note": "called Ravi"},
        {"x": 1.5},
        {"x": [1]},
        {"Bad Key": 1},
    ],
)
def test_payload_that_could_hold_case_data_is_refused(bad: dict[str, object]) -> None:
    with pytest.raises(ValueError, match="payload"):
        check_payload(bad)


@given(
    st.dictionaries(
        st.from_regex(r"[a-z][a-z_]{0,10}", fullmatch=True), st.integers(0, 10**8 - 1) | st.booleans()
    )
)
def test_counts_and_flags_are_accepted(payload: dict[str, object]) -> None:
    check_payload(payload)
