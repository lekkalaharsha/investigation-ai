"""M2.1-2.6, FR-5 - every synthetic file is checked row by row against the gold data."""

import io
import json
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import openpyxl
import pytest

from app.parsers.records import parse_file

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmarks" / "qa"))
from generate_cases import write_text_pdf

DATA = Path(__file__).resolve().parents[2] / "data" / "synthetic"
TRUTH = DATA / "truth"
MANIFEST = {f["file"]: f for f in json.loads((TRUTH / "manifest.json").read_text("utf-8"))["files"]}
GOLD: dict[str, dict[int, str]] = defaultdict(dict)
for _line in (TRUTH / "rows.jsonl").read_text("utf-8").splitlines():
    _row = json.loads(_line)
    GOLD[_row["file"]][_row["row"]] = _row["text"]

TYPES = {"CDR": "cdr", "IPDR": "ipdr", "CAF": "caf", "Bank Statement": "bank", "Other": "other"}
TABLES = [
    f for f, m in MANIFEST.items() if m["expected_status"] == "ready" and f not in ("bank_C.pdf", "notes.txt")
]


def parse(name: str, **kw: Any) -> Any:
    meta = MANIFEST[name]
    return parse_file(DATA / f"case_{meta['case']}" / name, TYPES[meta["expected_type"]], **kw)


def text_of(data: bytes, tmp_path: Path, record_type: str, name: str = "x.csv", **kw: Any) -> Any:
    path = tmp_path / name
    path.write_bytes(data)
    return parse_file(path, record_type, **kw)


@pytest.mark.parametrize("name", TABLES)
def test_rows_match_the_gold_data_and_bad_rows_are_reported(name: str) -> None:
    meta, got = MANIFEST[name], parse(name)
    assert got.error is None
    assert got.rows_read == meta["rows_read"]
    assert [(x["row_no"], x["reason"]) for x in got.rejected] == [
        (x["row"], x["reason"]) for x in meta["rejected"]
    ]
    assert len(got.records) == meta["rows_read"] - len(meta["rejected"])
    for record in got.records:
        assert record["raw"] == GOLD[name][record["row_no"]]
    assert got.sha256 == meta["sha256"]


def test_call_record_fields() -> None:
    got = parse("cdr_alpha.csv")
    assert got.records[0] == {
        "row_no": 1,
        "page_no": None,
        "raw": GOLD["cdr_alpha.csv"][1],
        "msisdn": "6000100001",
        "other_party": "6000100115",
        "direction": "out",
        "call_type": "MOC",
        "start_ts": "2026-09-01T07:47:20",
        "duration_s": 324,
        "imei": "990000000000011",
        "imsi": "001010000000001",
        "cell_id": "404007",
        "tower": "TEST-TOWER-Velachery",
    }
    incoming = got.records[1]
    assert (incoming["msisdn"], incoming["other_party"], incoming["direction"]) == (
        "6000100001",
        "6000100123",
        "in",
    )
    beta = parse("cdr_beta_C2.xlsx").records[0]
    assert (beta["msisdn"], beta["start_ts"], beta["duration_s"]) == (
        "6000100003",
        "2026-09-01T11:21:46",
        242,
    )


def test_internet_subscriber_and_bank_fields() -> None:
    ip = parse("ipdr_cgnat.csv").records[0]
    assert (ip["subscriber_id"], ip["private_ip"], ip["private_port"]) == (
        "6000100317",
        "10.20.18.237",
        16463,
    )
    assert (ip["public_ip"], ip["public_port"], ip["dest_ip"], ip["dest_port"]) == (
        "198.51.100.7",
        40671,
        "203.0.113.219",
        80,
    )
    assert (ip["start_ts"], ip["end_ts"]) == ("2026-10-12T00:18:04", "2026-10-12T00:49:04")
    assert (ip["bytes_up"], ip["bytes_down"]) == (10623, 567017)
    caf = parse("caf_subscribers.csv").records[0]
    assert (caf["msisdn"], caf["name"], caf["dob"], caf["activation_date"]) == (
        "6000100001",
        "Arun TestData",
        "1990-05-12",
        "2026-01-15",
    )
    assert (caf["iccid"], caf["id_type"], caf["circle"]) == ("89990000000000000011", "Aadhaar", "Tamil Nadu")
    bank = parse("bank_A.csv").records
    assert bank[0]["account_no"] == "900010000001"
    assert (bank[0]["txn_ts"], bank[0]["credit"], bank[0]["debit"], bank[0]["balance"]) == (
        "2026-09-01T10:00:00",
        "65000.00",
        None,
        "365000.00",
    )
    upi = bank[1]
    assert (upi["mode"], upi["reference_no"], upi["counterparty_name"], upi["counterparty_vpa"]) == (
        "upi",
        "525456434357",
        "Bharathi TestData",
        "bharathi@testbank",
    )
    assert parse("bank_B.csv").records[0]["account_no"] == "900020000002"


def test_pdf_statement_rows_cite_their_page() -> None:
    got = parse("bank_C.pdf")
    lines = [
        (page, " ".join(line.split()))  # the PDF reader reports runs of spaces as one
        for page, text in GOLD["bank_C.pdf"].items()
        for line in text.splitlines()
        if line[:2].isdigit()
    ]
    assert got.rows_read == len(lines) and got.rejected == []
    assert [(r["page_no"], " ".join(r["raw"].split())) for r in got.records] == lines
    first = got.records[0]
    assert (first["account_no"], first["txn_ts"], first["debit"], first["credit"], first["balance"]) == (
        "900030000003",
        "2026-10-01T00:00:00",
        "2078.05",
        None,
        "147921.95",
    )


def test_subscriber_form_as_a_text_pdf(tmp_path: Path) -> None:
    write_text_pdf(
        tmp_path / "caf.pdf",
        [
            [
                "CUSTOMER APPLICATION FORM",
                "Mobile No: 6000100009",
                "Subscriber Name: Test Person",
                "Father/Spouse Name: Other Person",
                "DOB: 02/03/1991",
                "Address: 1 Test Street, Chennai",
            ]
        ],
    )
    got = parse_file(tmp_path / "caf.pdf", "caf")
    assert got.error is None
    (record,) = got.records
    assert (record["msisdn"], record["name"], record["dob"], record["page_no"]) == (
        "6000100009",
        "Test Person",
        "1991-03-02",
        1,
    )


def test_an_unknown_layout_asks_for_the_columns(tmp_path: Path) -> None:
    data = b"Src,Dst,When,Secs\n6000100001,6000100002,01-09-2026 10:00:00,5\n"
    got = text_of(data, tmp_path, "cdr")
    assert (got.error, got.header, got.records) == ("unknown_layout", ["Src", "Dst", "When", "Secs"], [])
    again = text_of(data, tmp_path, "cdr", mapping={"a_party": 0, "b_party": 1, "datetime": 2, "duration": 3})
    assert again.error is None
    assert (again.records[0]["msisdn"], again.records[0]["duration_s"]) == ("6000100001", 5)


def test_other_column_names_dates_and_number_forms(tmp_path: Path) -> None:
    data = (
        b"Target No,Other Party No,Call Date,Call Time,Duration,Call Type\r\n"
        b"+916000100001,06000100002,2026/09/01,10:00:00,00:01:05,OUT\r\n"
        b"\r\n"
        b"Target No,Other Party No,Call Date,Call Time,Duration,Call Type\r\n"
        b"916000100001,6000100003,1-Sep-2026,9:05 PM,0,SMS-I\r\n"
    )
    got = text_of(data, tmp_path, "cdr")
    assert [
        (r["msisdn"], r["other_party"], r["start_ts"], r["duration_s"], r["direction"]) for r in got.records
    ] == [
        ("6000100001", "6000100002", "2026-09-01T10:00:00", 65, "out"),
        ("6000100001", "6000100003", "2026-09-01T21:05:00", 0, "in"),
    ]
    assert got.warnings == {"repeated_header": 1}
    assert [r["row_no"] for r in got.records] == [1, 4]


def test_numbers_and_dates_stored_as_numbers_in_excel(tmp_path: Path) -> None:
    import datetime as dt

    book = openpyxl.Workbook()
    book.active.append(["A Party", "B Party", "Date", "Time", "Duration"])
    book.active.append([6000100001, 6000100002.0, dt.datetime(2026, 9, 1), dt.time(10, 30), 61.0])
    b = io.BytesIO()
    book.save(b)
    got = text_of(b.getvalue(), tmp_path, "cdr", "x.xlsx")
    (record,) = got.records
    assert (record["msisdn"], record["other_party"], record["start_ts"], record["duration_s"]) == (
        "6000100001",
        "6000100002",
        "2026-09-01T10:30:00",
        61,
    )


def test_numbers_rounded_by_excel_are_flagged(tmp_path: Path) -> None:
    got = text_of(b"A Party,B Party,Date,IMEI\n6000100001,6000100002,01-09-2026,9.9E+14\n", tmp_path, "cdr")
    assert got.warnings == {"number_lost_precision": 1}


def test_other_files_are_kept_line_by_line() -> None:
    got = parse("notes.txt")
    assert (got.rows_read, len(got.records), got.rejected) == (3, 3, [])
    assert all(r["text"] for r in got.records)


def test_a_damaged_file_is_an_error_not_a_crash(tmp_path: Path) -> None:
    assert text_of(b"PK\x03\x04 nothing", tmp_path, "bank", "x.xlsx").error == "damaged_file"
    assert text_of(b"", tmp_path, "cdr").error == "empty_file"


@pytest.mark.parametrize("value", ["²", "1²", "١٢", "9" * 40])
def test_odd_digits_reject_one_row_and_not_the_file(value: str, tmp_path: Path) -> None:
    data = f"A Party,B Party,Date,Duration\n6000100001,6000100002,01-09-2026,{value}\n".encode()
    got = text_of(data, tmp_path, "cdr")
    assert got.error is None
    assert [x["reason"] for x in got.rejected] == ["bad_duration"]


def test_long_runs_of_text_do_not_stall_the_reader(tmp_path: Path) -> None:
    hostile = (
        "a/c"
        + " " * 20_000
        + "x\n"
        + "Date,Description,Debit,Balance\n"
        + "01-09-2026,"
        + "a." * 30_000
        + ",1,1\n"
    )
    began = time.monotonic()
    assert text_of(hostile.encode(), tmp_path, "bank").records
    assert time.monotonic() - began < 2


@pytest.mark.parametrize(
    ("limit", "value"), [("MAX_ROWS", 3), ("MAX_CELLS", 12), ("MAX_COLUMNS", 3), ("MAX_SHEETS", 1)]
)
def test_a_file_far_larger_than_real_evidence_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, limit: str, value: int
) -> None:
    book = openpyxl.Workbook()
    book.create_sheet("two")
    for sheet in book.worksheets:
        sheet.append(["A Party", "B Party", "Date", "Duration"])
        for _ in range(4):
            sheet.append(["6000100001", "6000100002", "01-09-2026", "1"])
    b = io.BytesIO()
    book.save(b)
    monkeypatch.setattr(f"app.parsers.read.{limit}", value)
    assert text_of(b.getvalue(), tmp_path, "cdr", "x.xlsx").error == "too_many_rows"


def test_a_long_text_file_stops_at_the_limit(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("app.parsers.read.MAX_ROWS", 3)
    for record_type in ("cdr", "other"):
        data = b"A Party,B Party,Date\n" + b"6000100001,6000100002,01-09-2026\n" * 10
        assert text_of(data, tmp_path, record_type).error == "too_many_rows"
