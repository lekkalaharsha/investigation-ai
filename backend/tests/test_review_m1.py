"""Findings of the independent M1 review, one test each."""

import contextlib
import io
import os
import zipfile
from pathlib import Path
from typing import Any

import openpyxl
import pytest
from conftest import Clock
from fastapi.testclient import TestClient
from test_cases_api import assign, confirm, files, new_case
from test_classify import run

from app.core.record_type import detect_record_type
from app.parsers.records import parse_file
from app.services import evidence
from app.services.evidence import Found, _problem

Headers = dict[str, str]
CDR = "A Party,B Party,Date,Duration\n6000100001,6000100002,01-09-2026,5\n"


def case_with(client: TestClient, officer: Headers, folder: Path, **contents: str) -> str:
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in contents.items():
        (folder / name.replace("__", ".")).write_text(text, encoding="utf-8")
    case_id = new_case(client, officer)
    assert assign(client, officer, case_id, folder).status_code == 200
    return case_id


def test_an_impossible_file_date_does_not_abort_the_scan(
    client: TestClient, officer: Headers, tmp_path: Path
) -> None:
    folder = tmp_path / "f"
    folder.mkdir()
    (folder / "a.csv").write_text(CDR, encoding="utf-8")
    os.utime(folder / "a.csv", (-10_000_000_000, -10_000_000_000))
    case_id = case_with(client, officer, folder, z__csv=CDR + "x")
    assert set(files(client, officer, case_id)) == {"a.csv", "z.csv"}


def test_an_unfinished_check_is_shown_and_blocks_the_import(
    client: TestClient, officer: Headers, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_id = case_with(client, officer, tmp_path / "f", a__csv=CDR)
    assert client.get(f"/api/cases/{case_id}", headers=officer).json()["scan_complete"] is True

    def dies(*args: Any, **kw: Any) -> Any:
        raise RuntimeError("closed in the middle")
        yield

    with monkeypatch.context() as m, contextlib.suppress(RuntimeError):
        m.setattr("app.services.cases.scan_folder", dies)
        client.post(f"/api/cases/{case_id}/scan", headers=officer)
    assert client.get(f"/api/cases/{case_id}", headers=officer).json()["scan_complete"] is False
    r = confirm(client, officer, case_id, [files(client, officer, case_id)["a.csv"]["id"]])
    assert r.json() == {"error": "scan_incomplete"}


def test_long_tamil_names_are_listed(client: TestClient, officer: Headers, tmp_path: Path) -> None:
    deep = tmp_path / "f"
    for _ in range(8):
        deep /= "கோப்புறை" * 12
    os.makedirs("\\\\?\\" + str(deep))
    with open("\\\\?\\" + str(deep / "a.csv"), "w", encoding="utf-8") as f:
        f.write(CDR)
    case_id = new_case(client, officer)
    assert assign(client, officer, case_id, tmp_path / "f").json()["files"] == 1


def test_a_workbook_that_states_the_wrong_size_keeps_its_columns(tmp_path: Path) -> None:
    book = openpyxl.Workbook()
    for row in CDR.splitlines():
        book.active.append(row.split(","))
    book.active.append(["x"])
    good = io.BytesIO()
    book.save(good)
    bad = io.BytesIO()
    with zipfile.ZipFile(good) as old, zipfile.ZipFile(bad, "w") as new:
        for name in old.namelist():
            data = old.read(name)
            if name.endswith("sheet1.xml"):
                start = data.index(b"<dimension")
                data = data[:start] + b'<dimension ref="A1"/>' + data[data.index(b"/>", start) + 2 :]
            new.writestr(name, data)
    assert run(bad.getvalue())[1] == "cdr"
    (tmp_path / "x.xlsx").write_bytes(bad.getvalue())
    assert parse_file(tmp_path / "x.xlsx", "cdr").records


def test_sheets_that_were_not_read_are_reported(tmp_path: Path) -> None:
    book = openpyxl.Workbook()
    for row in CDR.splitlines():
        book.active.append(row.split(","))
    book.create_sheet("other").append(["something", "else"])
    book.save(tmp_path / "x.xlsx")
    assert parse_file(tmp_path / "x.xlsx", "cdr").warnings == {"sheets_not_read": 1}


def test_a_file_that_was_locked_at_first_is_not_called_changed(
    client: TestClient, officer: Headers, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def locked(path: str, rel_path: str) -> Found:
        return _problem(path, rel_path, "unreadable", "in_use_or_no_permission")

    with monkeypatch.context() as m:
        m.setattr(evidence, "_read", locked)
        case_id = case_with(client, officer, tmp_path / "f", a__csv=CDR)
    counts = client.post(f"/api/cases/{case_id}/scan", headers=officer).json()
    assert (counts["files"], counts["changed"]) == (1, 0)
    rows = client.get(f"/api/cases/{case_id}/files", headers=officer).json()
    assert [(r["integrity"], r["status"]) for r in rows] == [("ok", "ready")]


def test_nothing_changes_under_a_running_check(
    client: TestClient, officer: Headers, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_id = case_with(client, officer, tmp_path / "f", a__csv=CDR)
    real, answers = evidence.scan_folder, []

    def scan_while_the_officer_clicks(*args: Any, **kw: Any) -> Any:
        url = f"/api/cases/{case_id}"
        answers.append(client.post(f"{url}/status", headers=officer, json={"status": "closed"}).json())
        answers.append(assign(client, officer, case_id, tmp_path).json())
        yield from real(*args, **kw)

    monkeypatch.setattr("app.services.cases.scan_folder", scan_while_the_officer_clicks)
    assert client.post(f"/api/cases/{case_id}/scan", headers=officer).status_code == 200
    assert answers == [{"error": "scan_running"}] * 2


def test_a_renamed_copy_of_an_imported_file_is_not_offered_again(
    client: TestClient, officer: Headers, tmp_path: Path
) -> None:
    folder = tmp_path / "f"
    case_id = case_with(client, officer, folder, original__csv=CDR)
    confirm(client, officer, case_id, [files(client, officer, case_id)["original.csv"]["id"]])
    (folder / "original.csv").rename(folder / "a.csv")
    client.post(f"/api/cases/{case_id}/scan", headers=officer)
    assert files(client, officer, case_id)["a.csv"]["same_as"] == "original.csv"


@pytest.mark.parametrize("tail", [b"\x1a", b"\x00", "த".encode()[:2]])
def test_a_stray_byte_does_not_make_a_text_file_unknown(tail: bytes) -> None:
    assert run(CDR.encode() * 3 + tail)[1:3] == ("cdr", "ready")


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("Search Value,Other_Party_No,Call Date,Call Type,Duration", "cdr"),
        ("AParty,BParty,CallDate,Duration", "cdr"),
        ("PrivateIP,PublicIP,StartTime", "ipdr"),
        ("Date,Particulars,DebitAmt,CreditAmt,Balance", "bank"),
        ("Mobile No,Name,Address,DOB", "caf"),
        ("Mobile No,Name of the Subscriber,Address,DOB", "caf"),
    ],
)
def test_more_column_spellings_are_recognised(header: str, expected: str) -> None:
    assert detect_record_type([header.split(",")])[0] == expected


@pytest.mark.parametrize(
    "letter",
    [
        "Kindly furnish the balance amount and transaction details of the account.",
        "Please provide calling number, called number, duration and call type.",
    ],
)
def test_a_letter_asking_for_records_is_not_a_record(letter: str) -> None:
    assert detect_record_type([["Sir,"], [letter], ["Yours faithfully"]])[0] == "other"


def test_the_same_crime_number_at_another_station_is_a_new_case(
    client: TestClient, officer: Headers, clock: Clock
) -> None:
    new_case(client, officer)
    new_case(client, officer, station="Another PS")


def test_windows_own_folders_on_a_drive_are_not_opened(
    client: TestClient, officer: Headers, tmp_path: Path
) -> None:
    (tmp_path / "f" / "$RECYCLE.BIN").mkdir(parents=True)
    (tmp_path / "f" / "$RECYCLE.BIN" / "old.csv").write_text(CDR, encoding="utf-8")
    case_id = case_with(client, officer, tmp_path / "f", a__csv=CDR)
    got = files(client, officer, case_id)
    assert set(got) == {"a.csv", "$RECYCLE.BIN"}
    assert got["$RECYCLE.BIN"]["status_reason"] == "system_folder"
