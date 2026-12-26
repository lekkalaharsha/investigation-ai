"""M2.6-2.9 - the confirmed files are read into the database, summarised, and survive a restart."""

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from conftest import superuser
from fastapi.testclient import TestClient
from test_cases_api import assign, confirm, files, new_case

from app.pg.manager import EmbeddedPostgres
from app.services.audit import AuditLog
from app.services.evidence import sha256_of
from app.services.imports import ImportService, read_here, read_in_child

Headers = dict[str, str]
DATA = Path(__file__).resolve().parents[2] / "data" / "synthetic"
MANIFEST = {f["file"]: f for f in json.loads((DATA / "truth" / "manifest.json").read_text("utf-8"))["files"]}
IMPORTED = ["cdr_alpha.csv", "cdr_beta_C2.xlsx", "ipdr_cgnat.csv", "caf_subscribers.csv", "bank_A.csv", "bank_B.csv",
            "bank_C.pdf", "notes.txt"]  # fmt: skip
TABLES = ["cdr_records", "ipdr_sessions", "caf_subscribers", "bank_transactions", "other_documents"]


def count(pg: EmbeddedPostgres, table: str) -> int:
    with superuser(pg) as c:
        return int(c.execute(f"SELECT count(*) FROM {table}").fetchone()[0])


def imports_of(client: TestClient, who: Headers, case_id: str) -> dict[str, dict[str, Any]]:
    r = client.get(f"/api/cases/{case_id}/imports", headers=who)
    assert r.status_code == 200, r.text
    return {f["rel_path"]: f for f in r.json()}


@pytest.fixture
def case_a(tmp_path: Path) -> Path:
    return Path(shutil.copytree(DATA / "case_A", tmp_path / "case A"))


@pytest.fixture
def confirmed(client: TestClient, officer: Headers, case_a: Path) -> str:
    case_id = new_case(client, officer)
    assert assign(client, officer, case_id, case_a).status_code == 200
    ids = files(client, officer, case_id)
    assert confirm(client, officer, case_id, [ids[n]["id"] for n in IMPORTED]).status_code == 202
    return case_id


def test_confirmed_files_are_imported_with_a_summary(
    client: TestClient,
    officer: Headers,
    confirmed: str,
    importer: ImportService,
    audit: AuditLog,
    pg: EmbeddedPostgres,
) -> None:
    assert count(pg, "cdr_records") == 0  # confirming alone reads nothing
    importer.run_pending()
    got = imports_of(client, officer, confirmed)
    assert set(got) == set(IMPORTED)
    for name in IMPORTED:
        meta = MANIFEST[name]
        summary = got[name]
        assert (summary["status"], summary["reason"]) == ("parsed", None), name
        if name != "bank_C.pdf":
            bad = len(meta.get("rejected", []))
            assert (summary["rows_read"], summary["rows_rejected"]) == (meta["rows_read"], bad), name
            assert summary["rows_ok"] == meta["rows_read"] - bad
    assert count(pg, "cdr_records") == 3092 - 4 + 355
    assert count(pg, "bank_transactions") == 313 + 139 + got["bank_C.pdf"]["rows_ok"]
    assert (count(pg, "ipdr_sessions"), count(pg, "caf_subscribers"), count(pg, "other_documents")) == (
        846,
        6,
        3,
    )
    file_id = got["cdr_alpha.csv"]["file_id"]
    rejected = client.get(f"/api/cases/{confirmed}/files/{file_id}/rejected", headers=officer).json()
    assert [(r["row_no"], r["reason"]) for r in rejected] == [
        (r["row"], r["reason"]) for r in MANIFEST["cdr_alpha.csv"]["rejected"]
    ]
    job = client.get(f"/api/cases/{confirmed}", headers=officer).json()["parse_job"]
    assert (job["status"], job["done"]) == ("done", len(IMPORTED))
    assert files(client, officer, confirmed)["cdr_alpha.csv"]["status"] == "parsed"
    parsed = [e for e in audit.of_case(confirmed) if e.action == "file_parsed"]
    assert len(parsed) == len(IMPORTED)
    assert {"rows": 3088, "rejected": 4} in [dict(e.payload) for e in parsed]


def test_stored_rows_keep_their_source_and_indian_time(
    client: TestClient, officer: Headers, confirmed: str, importer: ImportService, pg: EmbeddedPostgres
) -> None:
    importer.run_pending()
    with superuser(pg) as c:
        row = c.execute(
            "SELECT r.row_no, r.raw, r.start_ts AT TIME ZONE 'Asia/Kolkata', f.rel_path FROM cdr_records r"
            " JOIN files f ON f.id = r.file_id WHERE f.rel_path = 'cdr_alpha.csv' AND r.row_no = 1"
        ).fetchone()
    assert row[0] == 1 and row[1].startswith("6000100001 | 6000100115 | 01-09-2026 | 07:47:20")
    assert str(row[2]) == "2026-09-01 07:47:20"


def test_numbers_and_accounts_are_indexed_for_links_between_cases(
    confirmed: str, importer: ImportService, pg: EmbeddedPostgres
) -> None:
    importer.run_pending()
    with superuser(pg) as c:
        kinds = dict(c.execute("SELECT kind, count(*) FROM entity_index GROUP BY kind").fetchall())
        phone = c.execute(
            "SELECT count(*) FROM entity_index WHERE kind = 'phone' AND value_norm = '6000100001'"
        ).fetchone()[0]
    assert set(kinds) == {"phone", "imei", "account", "name", "ip", "vpa"}
    assert phone >= 3  # call list, another call list and the subscriber form


def test_an_interrupted_import_resumes_without_doubling_rows(
    client: TestClient,
    officer: Headers,
    confirmed: str,
    importer: ImportService,
    make_importer: Any,
    pg: EmbeddedPostgres,
) -> None:
    calls = []

    def dies_at_the_third(request: dict[str, Any]) -> dict[str, Any]:
        calls.append(request)
        if len(calls) == 3:
            raise KeyboardInterrupt  # the app is closed in the middle of the work
        return read_here(request)

    with pytest.raises(KeyboardInterrupt):
        make_importer(dies_at_the_third).run_pending()
    half = sum(count(pg, t) for t in TABLES)
    assert half > 0
    importer.run_pending()
    importer.run_pending()
    assert count(pg, "cdr_records") == 3443
    assert (
        count(pg, "bank_transactions")
        == 452 + imports_of(client, officer, confirmed)["bank_C.pdf"]["rows_ok"]
    )


def test_a_file_that_keeps_crashing_the_reader_fails_alone(
    client: TestClient, officer: Headers, confirmed: str, make_importer: Any
) -> None:
    def crash(request: dict[str, Any]) -> dict[str, Any]:
        if request["path"].endswith("notes.txt"):
            raise MemoryError
        return read_here(request)

    make_importer(crash).run_pending()
    got = imports_of(client, officer, confirmed)
    assert (got["notes.txt"]["status"], got["notes.txt"]["reason"]) == ("failed", "reader_crashed")
    assert got["cdr_alpha.csv"]["status"] == "parsed"


def test_a_file_changed_after_the_scan_is_not_imported(
    client: TestClient,
    officer: Headers,
    case_a: Path,
    confirmed: str,
    importer: ImportService,
    pg: EmbeddedPostgres,
) -> None:
    with (case_a / "bank_A.csv").open("a", encoding="utf-8") as f:
        f.write("30-11-2026 10:00,30-11-2026,UPI/1/x/y@z,1,5.00,,1.00\n")
    importer.run_pending()
    summary = imports_of(client, officer, confirmed)["bank_A.csv"]
    assert (summary["status"], summary["reason"]) == ("failed", "changed_since_scan")
    with superuser(pg) as c:
        n = c.execute("SELECT count(*) FROM bank_transactions WHERE account_no = '900010000001'").fetchone()[
            0
        ]
    assert n == 0


def test_the_officer_chooses_the_columns_of_an_unknown_layout_once(
    client: TestClient, officer: Headers, tmp_path: Path, importer: ImportService, pg: EmbeddedPostgres
) -> None:
    folder = tmp_path / "odd"
    folder.mkdir()
    header = "Src,Dst,When,Secs\n"
    (folder / "a.csv").write_text(header + "6000100001,6000100002,01-09-2026 10:00:00,5\n", encoding="utf-8")
    (folder / "b.csv").write_text(header + "6000100001,6000100003,02-09-2026 10:00:00,6\n", encoding="utf-8")
    case_id = new_case(client, officer)
    assign(client, officer, case_id, folder)
    ids = {n: f["id"] for n, f in files(client, officer, case_id).items()}
    for file_id in ids.values():
        url = f"/api/cases/{case_id}/files/{file_id}"
        assert client.patch(url, headers=officer, json={"record_type": "cdr"}).status_code == 204
    confirm(client, officer, case_id, [ids["a.csv"]])
    importer.run_pending()
    summary = imports_of(client, officer, case_id)["a.csv"]
    assert (summary["status"], summary["reason"]) == ("failed", "unknown_layout")
    assert summary["header"] == ["Src", "Dst", "When", "Secs"]
    assert summary["sample"][0][0] == "6000100001" and "a_party" in summary["fields"]
    url = f"/api/cases/{case_id}/files/{ids['a.csv']}/mapping"
    bad = client.post(url, headers=officer, json={"mapping": {"a_party": 0}})
    assert (bad.status_code, bad.json()) == (422, {"error": "mapping_incomplete"})
    good = {"mapping": {"a_party": 0, "b_party": 1, "datetime": 2, "duration": 3}}
    assert client.post(url, headers=officer, json=good).status_code == 202
    importer.run_pending()
    assert imports_of(client, officer, case_id)["a.csv"]["status"] == "parsed"
    confirm(client, officer, case_id, [ids["b.csv"]])  # the same layout again needs no questions
    importer.run_pending()
    assert imports_of(client, officer, case_id)["b.csv"]["status"] == "parsed"
    assert count(pg, "cdr_records") == 2


def test_confirmed_files_on_a_drive_with_a_new_letter(
    client: TestClient,
    officer: Headers,
    case_a: Path,
    confirmed: str,
    importer: ImportService,
    tmp_path: Path,
) -> None:
    importer.run_pending()
    moved = tmp_path / "new letter"
    case_a.rename(moved)
    other = tmp_path / "other"
    shutil.copytree(DATA / "case_B", other)
    assert assign(client, officer, confirmed, other).json() == {"error": "folder_fixed"}
    r = assign(client, officer, confirmed, moved)
    assert r.status_code == 200, r.text
    assert (r.json()["changed"], r.json()["missing"]) == (0, 0)
    assert files(client, officer, confirmed)["cdr_alpha.csv"]["status"] == "parsed"


def test_the_separate_reader_process_gives_the_same_result() -> None:
    request = {
        "path": str(DATA / "case_A" / "bank_B.csv"),
        "record_type": "bank",
        "mapping": None,
        "saved": [],
    }
    assert read_in_child(request) == read_here(request)


def test_a_file_that_cannot_be_stored_fails_alone_and_the_job_ends(
    client: TestClient, officer: Headers, confirmed: str, make_importer: Any
) -> None:
    def impossible(request: dict[str, Any]) -> dict[str, Any]:
        result = read_here(request)
        if request["path"].endswith("notes.txt"):
            result["records"][0]["row_no"] = "not a number"
        return result

    make_importer(impossible).run_pending()
    got = imports_of(client, officer, confirmed)
    assert (got["notes.txt"]["status"], got["notes.txt"]["reason"]) == ("failed", "import_failed")
    assert got["cdr_alpha.csv"]["status"] == "parsed"
    assert client.get(f"/api/cases/{confirmed}", headers=officer).json()["parse_job"]["status"] == "done"


def test_odd_characters_and_very_long_values_are_stored(
    client: TestClient, officer: Headers, tmp_path: Path, importer: ImportService, pg: EmbeddedPostgres
) -> None:
    folder = tmp_path / "odd"
    folder.mkdir()
    header = "A Party,B Party,Date,Duration,No\x00te\n"
    row = f"6000100001,6000100002,01-09-2026,5,{'x' * 20}\n"
    (folder / "a.csv").write_text(header + row, encoding="utf-8")
    (folder / "b.csv").write_text(
        "Mobile No,Subscriber Name,Address\n6000100001," + "name " * 3000 + ",x\n", encoding="utf-8"
    )
    case_id = new_case(client, officer)
    assign(client, officer, case_id, folder)
    confirm(client, officer, case_id, [f["id"] for f in files(client, officer, case_id).values()])
    importer.run_pending()
    assert {f["status"] for f in imports_of(client, officer, case_id).values()} == {"parsed"}


@pytest.mark.skipif(sys.platform != "win32", reason="Windows junctions")
def test_a_folder_swapped_for_a_link_is_not_followed(
    client: TestClient, officer: Headers, tmp_path: Path, importer: ImportService
) -> None:
    folder, elsewhere = tmp_path / "f", tmp_path / "elsewhere"
    for base in (folder / "sub", elsewhere):
        base.mkdir(parents=True)
        (base / "a.csv").write_text("A Party,B Party,Date\n6000100001,6000100002,01-09-2026\n", "utf-8")
    case_id = new_case(client, officer)
    assign(client, officer, case_id, folder)
    confirm(client, officer, case_id, [files(client, officer, case_id)["sub/a.csv"]["id"]])
    shutil.rmtree(folder / "sub")
    subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(folder / "sub"), str(elsewhere)], check=True, capture_output=True
    )
    importer.run_pending()
    assert imports_of(client, officer, case_id)["sub/a.csv"]["reason"] == "file_missing"
    assert sha256_of(folder, "sub/a.csv") is None
