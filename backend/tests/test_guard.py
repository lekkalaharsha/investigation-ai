"""04_ANSWER_POLICY.md section 3: what a draft must pass before an officer sees it."""

from datetime import datetime
from decimal import Decimal
from typing import Any

import pytest

from app.core.guard import violations
from app.llm.client import LlamaClient, ModelError
from app.llm.plan import apply_identifiers, from_question, language_of
from app.llm.render import indian

KNOWN = {
    "values": {
        "number": "6000100001",
        "count": 275,
        "first": datetime(2026, 9, 1, 7, 23, 47),
        "credit": Decimal("269472.64"),
        "ip": "198.51.100.7",
        "imei": "990000000000029",
    }
}


def check(draft: str, **kw: Any) -> list[str]:
    kw = {"language": "en"} | kw
    return violations(draft, "Who called 6000100009?", KNOWN, **kw)


def test_a_draft_that_only_restates_the_data_passes() -> None:
    draft = (
        "+91 60001 00001 has 275 records from 01-09-2026 07:23; Rs 2,69,472.64 was credited. 6000100009 none."
    )
    assert check(draft) == []


@pytest.mark.parametrize(
    "invented",
    [
        "6000100077",  # phone
        "990000000000011",  # IMEI
        "203.0.113.9",  # IP
        "2026-09-02",  # date
        "09:15",  # time
        "Rs 2,69,472.65",  # amount
        "276 records",  # count
    ],
)
def test_anything_not_in_the_data_is_caught(invented: str) -> None:
    assert check(f"The answer is {invented}.")[0].startswith("not_in_data")


def test_wording_rules() -> None:
    assert "verdict_wording" in check("The subscriber is a fraudster.")
    assert "unasked_legal_provision" in check("This falls under Section 318.")
    assert "pattern_not_called_indicator" in check("275 night records.", pattern=True)
    assert check("275 night records: an indicator to verify.", pattern=True) == []
    assert "legal_without_advisory_note" in check("275 records.", legal=True)
    assert "wrong_language" in check("275 பதிவுகள் உள்ளன")
    assert "wrong_language" in check("There are 275 records.", language="ta")


def test_identifiers_come_from_the_question_not_from_the_model() -> None:
    question = "2026-10-14 21:05 மணிக்கு பொது IP 198.51.100.7 போர்ட் 40012-ஐ பயன்படுத்தியவர் யார்? 6000100001"
    found = from_question(question, ["cdr_alpha.csv"])
    assert language_of(question) == "ta"
    args = apply_identifiers("ipdr_lookup", {"ip": "1.2.3.4", "port": 1, "junk": 2}, found)
    assert args == {"ip": "198.51.100.7", "port": 40012, "at": "2026-10-14T21:05:00"}
    assert apply_identifiers("record_count", {"number": "6999999999", "file": "made_up.csv"}, found) == {
        "number": "6000100001",
        "date_from": "2026-10-14",
        "date_to": "2026-10-14",
    }


def test_amounts_use_indian_grouping() -> None:
    assert (indian(Decimal("1234567.50")), indian(1000), indian(999)) == ("12,34,567.50", "1,000", "999")


def test_the_model_server_must_be_on_this_computer() -> None:
    with pytest.raises(ModelError):
        LlamaClient("http://203.0.113.5:8080", "x")
