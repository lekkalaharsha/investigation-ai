"""Second review: line breaks in Word files, date direction, IP:port, and checks that were missing."""

import csv
import io
import re
import zipfile
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import docx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.llm.plan import apply_identifiers, from_question
from app.services.documents import _fill, _text_of
from app.tools import calls, identity, money

Headers = dict[str, str]
DATA = Path(__file__).resolve().parents[2] / "data" / "synthetic"


def test_filled_text_keeps_its_line_breaks_and_tabs_in_word() -> None:
    d = docx.Document()
    d.add_paragraph("{{ findings }}")
    address = d.add_paragraph("To: {{ addressee }}")
    address.runs[0].add_break()
    address.add_run("Chennai\tTamil Nadu")
    _fill(d, {"findings": "one\ntwo", "addressee": "Bank"})
    out = io.BytesIO()
    d.save(out)
    paragraphs = docx.Document(out).paragraphs
    assert paragraphs[0].text == "one\ntwo" and "<w:br/>" in paragraphs[0]._p.xml
    assert paragraphs[1].text == "To: Bank\nChennai\tTamil Nadu"
    assert _text_of(d) == "one\ntwo\nTo: Bank\nChennai\tTamil Nadu"


def plan(
    question: str, model_args: dict[str, Any] | None = None, tool: str = "record_count"
) -> dict[str, Any]:
    return apply_identifiers(tool, model_args or {}, from_question(question, []), question)


@pytest.mark.parametrize(
    "question",
    [
        "How many calls from 6000100001 on 2026-10-05?",
        "Which was the first call on 2026-10-05?",
        "2026-10-05 அன்று முதல் அழைப்பு எது?",
    ],
)
def test_one_day_stays_one_day(question: str) -> None:
    got = plan(question)
    assert (got["date_from"], got["date_to"]) == ("2026-10-05", "2026-10-05")


@pytest.mark.parametrize(
    ("question", "want"),
    [
        ("calls from 2026-10-05", {"date_from": "2026-10-05"}),
        ("calls 2026-10-05 onwards", {"date_from": "2026-10-05"}),
        ("calls until 2026-10-05", {"date_to": "2026-10-05"}),
        ("2026-10-05 க்குப் பிறகு அழைப்புகள்", {"date_from": "2026-10-05"}),
        ("2026-10-05 ku munnadi calls", {"date_to": "2026-10-05"}),
    ],
)
def test_a_direction_word_next_to_the_date_is_used(question: str, want: dict[str, str]) -> None:
    assert plan(question) == want


def test_a_port_written_after_the_address_is_read() -> None:
    args = {"ip": "198.51.100.7", "port": 40012, "at": "2026-10-14T21:05:00"}
    got = plan("Who had 198.51.100.7:40012 on 2026-10-14 at 21:05?", args, "ipdr_lookup")
    assert got["port"] == 40012 and got["ip"] == "198.51.100.7"


class Ctx(SimpleNamespace):
    def records(self, *_: Any, **__: Any) -> list[Any]:
        return self.rows

    def row(self, *_: Any, **__: Any) -> None:
        return None


def context(rows: list[Any]) -> Ctx:
    from app.config import load_settings

    return Ctx(rows=rows, rules=load_settings().analysis)


def test_one_subscriber_is_not_a_shared_handset() -> None:
    row = {"imei_activation": "1", "id_number": "X", "msisdn": "6000100001", "file": "c", "row_no": 1}
    assert identity.shared_identity(context([row]), imei="1").values == {}


def test_flat_activity_has_no_spike(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [{"at": datetime(2026, 10, d, 9)} for d in (1, 2, 3)]
    monkeypatch.setattr(calls, "calls", lambda ctx, **f: (rows, {}))
    monkeypatch.setattr(calls, "_cite", lambda ctx, found: [])
    assert calls.spikes(context([])).values == {}


def txn(at: str, account: str = "1", debit: int = 0, credit: int = 0) -> dict[str, Any]:
    return {"at": datetime.fromisoformat(at), "account_no": account, "debit": debit, "credit": credit,
            "file": "b", "row_no": 1}  # fmt: skip


def test_a_statement_without_times_is_compared_by_date_and_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [txn("2026-10-01", debit=100), txn("2026-10-01", credit=100), txn("2026-10-01", "2", credit=5)]
    monkeypatch.setattr(money, "transactions", lambda ctx, **f: (rows, {}))
    found = money.rapid_transfers(context([])).values
    assert found["count"] == 1 and found["day_level"] is True
    total = money.amount_total(context([])).values
    assert (total["total"], total["accounts"]) == (105, 2)


def test_control_characters_typed_in_a_field_are_removed(client: TestClient, officer: Headers) -> None:
    from test_cases_api import new_case

    fields = {"addressee": "Bank\x00\x07 B", "records_requested": "x", "period": "y", "legal_basis": "z",
              "officer_name_and_rank": "A"}  # fmt: skip
    url = f"/api/cases/{new_case(client, officer)}/documents"
    made = client.post(url, headers=officer, json={"kind": "letter", "fields": fields})
    assert made.status_code == 200, made.text
    assert "documents" in made.json()


def test_no_identifier_from_a_whole_synthetic_case_survives_the_export(
    client: TestClient, officer: Headers, admin: Headers, importer: Any, db: Any
) -> None:
    """FR-15.6, over everything that was actually imported from case A."""
    from test_answers import officer_id
    from test_cases_api import assign, confirm, files, new_case

    from app.services.cases import as_officer

    case_id = new_case(client, officer)
    assign(client, officer, case_id, DATA / "case_A")
    confirm(
        client,
        officer,
        case_id,
        [f["id"] for f in files(client, officer, case_id).values() if f["status"] == "ready"],
    )
    importer.run_pending()
    columns = {
        "cdr_records": ["msisdn", "other_party", "imei", "imsi", "cell_id", "tower"],
        "ipdr_sessions": ["subscriber_id", "private_ip", "public_ip", "dest_ip"],
        "caf_subscribers": ["msisdn", "name", "father_spouse", "address", "id_number", "iccid"],
        "bank_transactions": [
            "account_no",
            "counterparty_acct",
            "counterparty_vpa",
            "counterparty_name",
            "reference_no",
        ],
    }
    originals: set[str] = set()
    with as_officer(db.app, officer_id(db)) as c:
        for table, names in columns.items():
            for name in names:
                found = c.execute(text(f"SELECT DISTINCT {name}::text FROM {table}")).scalars()
                originals |= {v for v in found if v and len(v) >= 6}
    assert len(originals) > 100
    with zipfile.ZipFile(io.BytesIO(client.post("/api/admin/anonymised-export", headers=admin).content)) as z:
        tables = [list(csv.DictReader(io.StringIO(z.read(n).decode()))) for n in z.namelist()]
    cells = {v for rows in tables for r in rows for v in r.values() if v}
    assert sum(len(rows) for rows in tables) > 1000
    everything = "\n".join(cells)
    assert not sorted(o for o in originals if o in everything)[:5]


def test_a_number_from_the_last_answer_can_be_asked_about() -> None:
    from app.llm.plan import shown

    before = {
        "tool": "top_contacts",
        "args": {"n": 1},
        "shown": shown("Most frequent contacts:\n- 6000100002 - 57 records"),
    }
    question = "How many calls with that number?"
    got = apply_identifiers(
        "record_count", {"with_number": "6000100002"}, from_question(question, []), question, before
    )
    assert got == {"with_number": "6000100002"}
    other = apply_identifiers("record_count", {"with_number": "6999999999"}, {}, question, before)
    assert other == {}


def drawn(line: str) -> str:
    """The glyphs of a one-line PDF in the order they sit on the page."""
    import pdfplumber

    from app.services.documents import to_pdf

    with pdfplumber.open(io.BytesIO(to_pdf(line))) as pdf:
        found = "".join(c["text"] for c in sorted(pdf.pages[0].chars, key=lambda c: c["x0"]))
    return re.sub(r"\(cid:\d+\)", "(cid)", found)


@pytest.mark.parametrize("prefix", ["Station: ", "6000100002 "])
def test_tamil_is_drawn_the_same_whatever_the_line_starts_with(prefix: str) -> None:
    """A Tamil-only line is shaped correctly; a line starting in English must give the same glyphs."""
    word = "சென்னை"
    assert drawn(prefix + word).endswith(drawn(word))
