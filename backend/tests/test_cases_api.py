"""M1.1-M1.5 - cases, folder, inventory and confirmation through the real API (FR-2, 3, 4)."""

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from conftest import OFFICER, Clock, login, superuser
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import Database
from app.pg.manager import EmbeddedPostgres
from app.services import evidence
from app.services.audit import AuditLog
from app.services.evidence import Found, _problem

Headers = dict[str, str]
DATA = Path(__file__).resolve().parents[2] / "data" / "synthetic"
MANIFEST = json.loads((DATA / "truth" / "manifest.json").read_text(encoding="utf-8"))["files"]
CASE = {
    "crime_no": "TN/CCW/0001/2026",
    "incident_date": "2026-11-30",
    "station": "Cyber Crime PS",
    "district": "Chennai",
    "description": "சோதனை வழக்கு",
}


def new_case(client: TestClient, who: Headers, **changes: str) -> str:
    r = client.post("/api/cases", headers=who, json=CASE | changes)
    assert r.status_code == 201, r.text
    case_id: str = r.json()["id"]
    return case_id


def assign(client: TestClient, who: Headers, case_id: str, folder: Path) -> Any:
    return client.post(f"/api/cases/{case_id}/folder", headers=who, json={"path": str(folder)})


def files(client: TestClient, who: Headers, case_id: str) -> dict[str, dict[str, Any]]:
    r = client.get(f"/api/cases/{case_id}/files", headers=who)
    assert r.status_code == 200, r.text
    return {f["rel_path"]: f for f in r.json()}


def confirm(client: TestClient, who: Headers, case_id: str, ids: list[str]) -> Any:
    return client.post(f"/api/cases/{case_id}/parse", headers=who, json={"file_ids": ids})


@pytest.fixture
def case_a(tmp_path: Path) -> Path:
    return Path(shutil.copytree(DATA / "case_A", tmp_path / "pen drive" / "case A"))


@pytest.fixture
def scanned(client: TestClient, officer: Headers, case_a: Path) -> str:
    case_id = new_case(client, officer)
    assert assign(client, officer, case_id, case_a).status_code == 200
    return case_id


@pytest.fixture
def other_officer(client: TestClient, admin: Headers) -> Headers:
    body = {"username": "officer.two", "password": "another long phrase", "role": "io"}
    assert client.post("/api/admin/users", headers=admin, json=body).status_code == 201
    return login(client, "officer.two", "another long phrase")


# -- cases --------------------------------------------------------------------------------------------


def test_create_list_and_reopen_a_case(client: TestClient, officer: Headers, clock: Clock) -> None:
    first = new_case(client, officer)
    clock.advance(minutes=10)
    second = new_case(client, officer, crime_no="TN/CCW/0002/2026")
    listed = client.get("/api/cases", headers=officer).json()
    assert [c["id"] for c in listed] == [second, first]
    clock.advance(minutes=10)
    changed = client.patch(f"/api/cases/{first}", headers=officer, json={"station": "Central"})
    assert changed.status_code == 204
    listed = client.get("/api/cases", headers=officer).json()
    assert [c["id"] for c in listed] == [first, second]
    assert listed[0]["status"] == "open"
    assert listed[0]["last_activity_at"].startswith("2026-12-28T09:20")

    for status in ("closed", "open"):
        r = client.post(f"/api/cases/{first}/status", headers=officer, json={"status": status})
        assert r.status_code == 204
    again = client.get(f"/api/cases/{first}", headers=login(client, *OFFICER)).json()
    assert {k: again[k] for k in CASE} == CASE | {"station": "Central"}
    history = client.get(f"/api/cases/{first}/history", headers=login(client, *OFFICER)).json()
    assert [h["action"] for h in reversed(history)] == [
        "case_created", "case_updated", "case_closed", "case_reopened", "case_opened",
    ]  # fmt: skip


def test_a_closed_case_cannot_be_changed(client: TestClient, officer: Headers, case_a: Path) -> None:
    case_id = new_case(client, officer)
    client.post(f"/api/cases/{case_id}/status", headers=officer, json={"status": "closed"})
    assert client.patch(f"/api/cases/{case_id}", headers=officer, json={"station": "X"}).json() == {
        "error": "case_closed"
    }
    assert assign(client, officer, case_id, case_a).status_code == 409


@pytest.mark.parametrize(
    ("change", "status", "code"),
    [
        ({"crime_no": "  "}, 422, "crime_no_missing"),
        ({"station": ""}, 422, "station_missing"),
        ({"district": " "}, 422, "district_missing"),
        ({"incident_date": "2026-12-30"}, 422, "incident_date_in_future"),
        ({"incident_date": "30-11-2026"}, 422, "invalid_request"),
        ({"crime_no": " tn/ccw/0001/2026 "}, 409, "crime_no_taken"),
    ],
)
def test_wrong_details_are_refused(
    client: TestClient, officer: Headers, change: dict[str, str], status: int, code: str
) -> None:
    new_case(client, officer)
    fresh = {"crime_no": "TN/CCW/0009/2026"}
    r = client.post("/api/cases", headers=officer, json=CASE | fresh | change)
    assert (r.status_code, r.json()) == (status, {"error": code})


def test_another_officer_sees_nothing(
    client: TestClient, officer: Headers, other_officer: Headers, scanned: str, case_a: Path
) -> None:
    file_id = files(client, login(client, *OFFICER), scanned)["bank_A.csv"]["id"]
    assert client.get("/api/cases", headers=other_officer).json() == []
    base = f"/api/cases/{scanned}"
    calls: list[tuple[str, str, Any]] = [
        ("GET", base, None),
        ("GET", f"{base}/files", None),
        ("GET", f"{base}/history", None),
        ("PATCH", base, {"station": "X"}),
        ("POST", f"{base}/status", {"status": "closed"}),
        ("POST", f"{base}/folder", {"path": str(case_a)}),
        ("POST", f"{base}/scan", None),
        ("POST", f"{base}/parse", {"file_ids": [file_id]}),
        ("PATCH", f"{base}/files/{file_id}", {"record_type": "cdr"}),
    ]
    for method, url, body in calls:
        r = client.request(method, url, headers=other_officer, json=body)
        assert (r.status_code, r.json()) == (404, {"error": "case_not_found"}), (method, url)
    # the same crime number is not a hint that someone else has it
    new_case(client, other_officer)


def test_the_database_itself_hides_other_officers_cases(db: Database, scanned: str) -> None:
    """Row-level security: a query that forgets the owner still returns nothing."""
    with db.app.begin() as c:
        for table in ("cases", "files", "jobs"):
            assert c.execute(text(f"SELECT count(*) FROM {table}")).scalar() == 0


# -- folder and inventory -------------------------------------------------------------------------------


def test_inventory_matches_the_manifest_and_then_waits(
    client: TestClient, officer: Headers, scanned: str, db: Database, audit: AuditLog
) -> None:
    got = files(client, officer, scanned)
    types = {"Bank Statement": "bank", "Unknown": "unknown"}
    expected = {
        f["file"]: (
            types.get(f["expected_type"], f["expected_type"].lower()),
            f["expected_status"].replace(" ", "_").lower(),
            f["bytes"],
            f["sha256"],
        )
        for f in MANIFEST
        if f["case"] == "A"
    }
    assert {k: (f["record_type"], f["status"], f["size"], f["sha256"]) for k, f in got.items()} == expected
    assert all(f["first_read_at"] for f in got.values())
    (done,) = [r for r in audit.page() if r.action == "scan_done"]
    assert done.case_id == scanned
    assert done.payload == {
        "files": 11, "ready": 8, "needs_ocr": 1, "unsupported": 1, "unreadable": 1, "changed": 0, "missing": 0, "unverified": 0,
    }  # fmt: skip
    # FR-3.3: nothing has been parsed or queued
    assert client.get(f"/api/cases/{scanned}", headers=officer).json()["parse_job"] is None


def test_only_an_officer_action_creates_a_case_or_assigns_a_folder(
    client: TestClient, officer: Headers, case_a: Path, audit: AuditLog
) -> None:
    (case_a / "TN-CCW-0002-2026").mkdir()
    case_id = new_case(client, officer)
    assert client.get(f"/api/cases/{case_id}", headers=officer).json()["evidence_folder"] is None
    assert client.post(f"/api/cases/{case_id}/scan", headers=officer).json() == {"error": "no_folder"}
    assign(client, officer, case_id, case_a)
    client.post(f"/api/cases/{case_id}/scan", headers=officer)
    assert len(client.get("/api/cases", headers=officer).json()) == 1
    actions = [r.action for r in audit.page()]
    assert (actions.count("case_created"), actions.count("folder_assigned")) == (1, 1)


def test_one_case_one_folder(
    client: TestClient, officer: Headers, scanned: str, case_a: Path, tmp_path: Path
) -> None:
    second = new_case(client, officer, crime_no="TN/CCW/0002/2026")
    (case_a / "sub").mkdir()
    for folder in (case_a, case_a / "sub", case_a.parent):
        r = assign(client, officer, second, folder)
        assert (r.status_code, r.json()) == (409, {"error": "folder_in_use"})
    # a wrong choice can be corrected until files were confirmed
    right = tmp_path / "right one"
    shutil.copytree(DATA / "case_B", right)
    assert assign(client, officer, scanned, right).status_code == 200
    got = files(client, officer, scanned)
    assert set(got) == {"cdr_alpha_B.csv", "ipdr_B.csv", "bank_B2.csv"}
    assert confirm(client, officer, scanned, [got["ipdr_B.csv"]["id"]]).status_code == 202
    assert assign(client, officer, scanned, case_a).json() == {"error": "folder_fixed"}


def test_bad_folder_is_explained(client: TestClient, officer: Headers, tmp_path: Path) -> None:
    case_id = new_case(client, officer)
    r = assign(client, officer, case_id, tmp_path / "nowhere")
    assert (r.status_code, r.json()) == (422, {"error": "folder_not_found"})
    r = client.post(f"/api/cases/{case_id}/folder", headers=officer, json={"path": r"\\server\x"})
    assert r.json() == {"error": "folder_not_local"}


def test_rescan_keeps_the_first_hash_and_reports_changes(
    client: TestClient, officer: Headers, scanned: str, case_a: Path, audit: AuditLog, clock: Clock
) -> None:
    before = files(client, officer, scanned)
    (case_a / "notes.txt").write_text("changed afterwards", encoding="utf-8")
    (case_a / "tool.bin").unlink()
    (case_a / "late.txt").write_text("arrived later", encoding="utf-8")
    clock.advance(minutes=5)
    r = client.post(f"/api/cases/{scanned}/scan", headers=officer).json()
    assert (r["changed"], r["missing"], r["files"]) == (1, 1, 11)

    rows = client.get(f"/api/cases/{scanned}/files", headers=officer).json()
    notes = sorted((f for f in rows if f["rel_path"] == "notes.txt"), key=lambda f: f["first_read_at"])
    assert [f["integrity"] for f in notes] == ["changed", "ok"]
    assert (notes[0]["id"], notes[0]["sha256"]) == (before["notes.txt"]["id"], before["notes.txt"]["sha256"])
    assert notes[1]["sha256"] != notes[0]["sha256"]
    now = {f["rel_path"]: f for f in rows}
    assert now["tool.bin"]["integrity"] == "missing"
    assert now["late.txt"]["status"] == "ready"
    checked = now["bank_A.csv"].pop("last_checked_at")
    assert checked > before["bank_A.csv"].pop("last_checked_at")
    assert now["bank_A.csv"] == before["bank_A.csv"]
    (event,) = [e for e in audit.page() if e.action == "evidence_changed"]
    assert event.source_ref == notes[0]["id"]
    assert confirm(client, officer, scanned, [notes[0]["id"]]).json() == {"error": "file_not_ready"}


def test_the_app_cannot_rewrite_a_hash(
    db: Database, scanned: str, client: TestClient, officer: Headers
) -> None:
    from sqlalchemy.exc import ProgrammingError

    for column in ("sha256", "first_read_at", "rel_path", "size"):
        with pytest.raises(ProgrammingError, match="permission denied"), db.app.begin() as c:
            c.execute(text(f"UPDATE files SET {column} = NULL"))


def test_choosing_folders_again_never_loses_a_first_hash(
    client: TestClient, officer: Headers, scanned: str, case_a: Path, tmp_path: Path, pg: EmbeddedPostgres
) -> None:
    before = files(client, officer, scanned)["notes.txt"]
    (case_a / "notes.txt").write_text("changed", encoding="utf-8")
    # the same folder again is only a rescan, so the change shows
    assert assign(client, officer, scanned, case_a).json()["changed"] == 1
    other = tmp_path / "other"
    shutil.copytree(DATA / "case_B", other)
    assign(client, officer, scanned, other)
    assert "notes.txt" not in files(client, officer, scanned)
    with superuser(pg) as c:
        kept = c.execute("SELECT sha256 FROM files WHERE rel_path = 'notes.txt'").fetchall()
    assert (before["sha256"],) in kept


def test_going_back_to_a_folder_compares_with_its_first_hashes(
    client: TestClient, officer: Headers, scanned: str, case_a: Path, tmp_path: Path, audit: AuditLog
) -> None:
    before = files(client, officer, scanned)
    other = tmp_path / "other"
    shutil.copytree(DATA / "case_B", other)
    assign(client, officer, scanned, other)
    (case_a / "bank_A.csv").write_bytes(b"swapped while the case pointed elsewhere")
    counts = assign(client, officer, scanned, case_a).json()
    assert (counts["files"], counts["changed"], counts["missing"]) == (11, 1, 0)
    rows = client.get(f"/api/cases/{scanned}/files", headers=officer).json()
    assert {f["integrity"] for f in rows if f["rel_path"] == "bank_A.csv"} == {"ok", "changed"}
    assert before["bank_A.csv"]["sha256"] in {f["sha256"] for f in rows if f["integrity"] == "changed"}
    assert files(client, officer, scanned)["cdr_alpha.csv"]["id"] == before["cdr_alpha.csv"]["id"]
    assert [e.source_ref for e in audit.of_case(scanned) if e.action == "evidence_changed"] == [
        before["bank_A.csv"]["id"]
    ]


def test_a_file_that_cannot_be_checked_is_not_called_unchanged(
    client: TestClient, officer: Headers, scanned: str, case_a: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (case_a / "bank_A.csv").rename(case_a.parent / "away.csv")
    client.post(f"/api/cases/{scanned}/scan", headers=officer)
    assert files(client, officer, scanned)["bank_A.csv"]["integrity"] == "missing"
    (case_a.parent / "away.csv").rename(case_a / "bank_A.csv")

    def locked(path: str, rel_path: str) -> Found:
        return _problem(path, rel_path, "unreadable", "in_use_or_no_permission")

    with monkeypatch.context() as m:
        m.setattr(evidence, "_read", locked)
        client.post(f"/api/cases/{scanned}/scan", headers=officer)
    got = files(client, officer, scanned)["bank_A.csv"]
    assert (got["integrity"], got["status"]) == ("unverified", "ready")
    assert confirm(client, officer, scanned, [got["id"]]).json() == {"error": "file_not_ready"}
    client.post(f"/api/cases/{scanned}/scan", headers=officer)
    assert files(client, officer, scanned)["bank_A.csv"]["integrity"] == "ok"


def test_same_content_twice_is_pointed_out(
    client: TestClient, officer: Headers, scanned: str, case_a: Path
) -> None:
    shutil.copy(case_a / "bank_B.csv", case_a / "bank_B copy.csv")
    client.post(f"/api/cases/{scanned}/scan", headers=officer)
    got = files(client, officer, scanned)
    assert got["bank_B copy.csv"]["same_as"] == "bank_B.csv"
    assert got["bank_B.csv"]["same_as"] is None
    both = [got["bank_B copy.csv"]["id"], got["bank_B.csv"]["id"]]
    assert confirm(client, officer, scanned, both).json() == {"error": "same_file_twice"}


# -- confirm ----------------------------------------------------------------------------------------------


def test_correct_a_type_and_confirm_a_subset(
    client: TestClient, officer: Headers, scanned: str, audit: AuditLog
) -> None:
    got = files(client, officer, scanned)
    note = f"/api/cases/{scanned}/files/{got['notes.txt']['id']}"
    assert client.patch(note, headers=officer, json={"record_type": "cdr"}).status_code == 204
    assert client.patch(note, headers=officer, json={"record_type": "secret"}).status_code == 422
    after = files(client, officer, scanned)["notes.txt"]
    assert (after["record_type"], after["detected_type"], after["type_corrected"]) == ("cdr", "other", True)
    # a rescan does not undo the officer's correction
    client.post(f"/api/cases/{scanned}/scan", headers=officer)
    assert files(client, officer, scanned)["notes.txt"]["record_type"] == "cdr"

    chosen = [got["cdr_alpha.csv"]["id"], got["bank_A.csv"]["id"]]
    r = confirm(client, officer, scanned, chosen)
    assert r.status_code == 202
    job = client.get(f"/api/cases/{scanned}", headers=officer).json()["parse_job"]
    assert (job["id"], job["files"]) == (r.json()["job_id"], 2)
    (event,) = [e for e in audit.page() if e.action == "parse_confirmed"]
    assert (event.case_id, event.payload) == (scanned, {"files": 2})
    (corrected,) = [e for e in audit.page() if e.action == "file_type_corrected"]
    assert (corrected.source_ref, corrected.payload) == (after["id"], {"from": "other", "to": "cdr"})


@pytest.mark.parametrize("name", ["scan_no_text.pdf", "corrupt_stmt.xlsx", "tool.bin"])
def test_files_that_are_not_ready_cannot_be_confirmed(
    client: TestClient, officer: Headers, scanned: str, name: str
) -> None:
    got = files(client, officer, scanned)
    r = confirm(client, officer, scanned, [got["bank_A.csv"]["id"], got[name]["id"]])
    assert (r.status_code, r.json()) == (409, {"error": "file_not_ready"})
    assert client.get(f"/api/cases/{scanned}", headers=officer).json()["parse_job"] is None


def test_confirm_needs_files_of_this_case(client: TestClient, officer: Headers, scanned: str) -> None:
    assert confirm(client, officer, scanned, []).json() == {"error": "nothing_selected"}
    second = new_case(client, officer, crime_no="TN/CCW/0002/2026")
    foreign = files(client, officer, scanned)["bank_A.csv"]["id"]
    assert confirm(client, officer, second, [foreign]).json() == {"error": "file_not_found"}


def test_reloading_the_screen_is_not_recorded_as_opening_the_case(
    client: TestClient, officer: Headers, scanned: str, audit: AuditLog
) -> None:
    def opened() -> int:
        return sum(e.action == "case_opened" for e in audit.of_case(scanned))

    before = opened()
    client.get(f"/api/cases/{scanned}?reload=true", headers=officer)
    assert opened() == before + 1  # the first read in a session is always recorded
    client.get(f"/api/cases/{scanned}?reload=true", headers=officer)
    assert opened() == before + 1
    client.get(f"/api/cases/{scanned}", headers=officer)
    assert opened() == before + 2


def test_a_wrong_folder_can_be_replaced_until_files_are_confirmed(
    client: TestClient,
    officer: Headers,
    case_a: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case_id = new_case(client, officer)
    huge = tmp_path / "huge"
    huge.mkdir()
    for n in range(20):
        (huge / f"{n}.txt").write_text("x", encoding="utf-8")
    monkeypatch.setattr(evidence, "MAX_FILES", 15)
    assert assign(client, officer, case_id, huge).json() == {"error": "too_many_files"}
    assert assign(client, officer, case_id, case_a).status_code == 200
    details = client.get(f"/api/cases/{case_id}", headers=officer).json()
    assert details["folder_fixed"] is False
    confirm(client, officer, case_id, [files(client, officer, case_id)["notes.txt"]["id"]])
    assert client.get(f"/api/cases/{case_id}", headers=officer).json()["folder_fixed"] is True
