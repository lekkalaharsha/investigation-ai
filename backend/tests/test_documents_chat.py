"""Chat (FR-7, 11), documents (FR-4.3, 12), anonymised export (FR-15.6) and password change."""

import base64
import io
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any

import pytest
from conftest import OFFICER
from fastapi.testclient import TestClient
from test_answers import one_case
from test_cases_api import new_case

from app.services.imports import ImportService

ROOT = Path(__file__).resolve().parents[2]
Headers = dict[str, str]


@pytest.fixture
def case_id(client: TestClient, officer: Headers, importer: ImportService, tmp_path: Path) -> str:
    return one_case(client, officer, importer, tmp_path / "evidence", "TN/1/2026")


def ask(client: TestClient, officer: Headers, case_id: str, **body: Any) -> Any:
    return client.post(f"/api/cases/{case_id}/chat", headers=officer, json=body)


def test_an_analysis_can_be_run_without_a_model_and_is_kept(
    client: TestClient, officer: Headers, admin: Headers, case_id: str
) -> None:
    r = ask(client, officer, case_id, tool="record_count")
    assert r.json()["body"] == "Matching call records: 1."
    source = r.json()["meta"]["sources"][0]
    assert (source["case"], source["file"], source["row"]) == ("TN/1/2026", "a.csv", 1)
    history = client.get(f"/api/cases/{case_id}/chat", headers=officer).json()
    assert [m["role"] for m in history] == ["officer", "assistant"]
    audit = client.get("/api/admin/audit", headers=admin).json()
    assert any(a["action"] == "chat_answered" and a["payload"]["tool"] == "record_count" for a in audit)


def test_a_typed_question_needs_a_model(client: TestClient, officer: Headers, case_id: str) -> None:
    r = ask(client, officer, case_id, question="How many records?")
    assert (r.status_code, r.json()) == (409, {"error": "model_unavailable"})


def test_one_case_never_sees_another_cases_chat(client: TestClient, officer: Headers, case_id: str) -> None:
    ask(client, officer, case_id, tool="record_count")
    other = new_case(client, officer, crime_no="TN/2/2026")
    assert client.get(f"/api/cases/{other}/chat", headers=officer).json() == []
    assert ask(client, officer, other, tool="record_count").json()["meta"]["refused"] is True


def generate(client: TestClient, officer: Headers, case_id: str, **body: Any) -> Any:
    return client.post(f"/api/cases/{case_id}/documents", headers=officer, json=body)


def check(path: Path, kind: str, sources: str) -> None:
    done = subprocess.run(
        [sys.executable, str(ROOT / "benchmarks" / "qa" / "check_documents.py"), "--kind", kind, "--file", str(path),
         "--case-no", "TN/1/2026", "--user", OFFICER[0], "--truth", str(path.parent), "--sources", sources],
        capture_output=True, text=True,
    )  # fmt: skip
    assert done.returncode == 0, done.stdout


LETTER = {
    "addressee": "Nodal Officer, Telco-Alpha",
    "records_requested": "CDR of 6000100002",
    "period": "01-09-2026 to 30-11-2026",
    "legal_basis": "Notice issued by the investigating officer",
    "officer_name_and_rank": "A. Officer, Inspector",
}


def test_documents_of_each_kind_pass_the_checker(
    client: TestClient, officer: Headers, case_id: str, tmp_path: Path
) -> None:
    import hashlib
    import json

    sha = hashlib.sha256((tmp_path / "evidence" / "a.csv").read_bytes()).hexdigest()
    out = tmp_path / "check"
    out.mkdir()
    (out / "manifest.json").write_text(json.dumps({"files": [{"file": "a.csv", "sha256": sha}]}))
    for kind, extensions in (("report", ["docx", "pdf"]), ("letter", ["docx", "pdf"]), ("email", ["txt"])):
        made = generate(client, officer, case_id, kind=kind, fields=LETTER).json()["documents"]
        assert [d["format"] for d in made] == extensions
        got = client.get(f"/api/cases/{case_id}/documents/{made[0]['id']}", headers=officer)
        path = out / f"{kind}.{extensions[0]}"
        path.write_bytes(got.content)
        check(path, kind, "a.csv" if kind == "report" else "")
        if extensions[-1] == "pdf":
            pdf = client.get(f"/api/cases/{case_id}/documents/{made[1]['id']}", headers=officer)
            assert pdf.content.startswith(b"%PDF")


def test_missing_fields_are_asked_for_and_nothing_is_written(
    client: TestClient, officer: Headers, case_id: str
) -> None:
    r = generate(client, officer, case_id, kind="letter", fields={"addressee": "Bank"}).json()
    assert r["missing"] == ["officer_name_and_rank", "records_requested", "period", "legal_basis"]
    assert client.get(f"/api/cases/{case_id}/documents", headers=officer).json() == []


def test_a_second_generation_is_a_new_version(client: TestClient, officer: Headers, case_id: str) -> None:
    for version in (1, 2):
        made = generate(client, officer, case_id, kind="email", fields=LETTER).json()["documents"]
        assert made[0]["version"] == version
    assert len(client.get(f"/api/cases/{case_id}/documents", headers=officer).json()) == 2


def test_template_code_is_not_run_and_letters_cannot_name_sources(
    client: TestClient, officer: Headers, case_id: str
) -> None:
    def save(kind: str, body: str) -> Any:
        content = base64.b64encode(body.encode()).decode()
        return client.post(
            "/api/templates",
            headers=officer,
            json={"name": body[:20], "kind": kind, "content_base64": content},
        )

    assert save("letter", "{{ source_files }}").json() == {"error": "report_fields_in_letter"}
    template = save("email", "{% for x in range(9) %} {{ case_number }}").json()["id"]
    r = generate(client, officer, case_id, kind="email", template_id=template)
    assert r.json() == {"error": "unfilled_placeholder"}


def test_the_export_is_anonymised_and_admin_only(
    client: TestClient, officer: Headers, admin: Headers, case_id: str
) -> None:
    r = client.post("/api/admin/anonymised-export", headers=admin)
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        everything = "".join(z.read(n).decode() for n in z.namelist())
    assert "6000100001" not in everything and "6000100002" not in everything
    assert "TN/1/2026" not in everything and "a.csv" not in everything
    assert "PH-" in everything and "CASE-" in everything
    assert client.post("/api/admin/anonymised-export", headers=officer).status_code == 403


def test_a_user_changes_their_own_password(client: TestClient, officer: Headers) -> None:
    url = "/api/auth/password"
    wrong = client.post(url, headers=officer, json={"current": "not this one", "new": "another long one"})
    assert wrong.json() == {"error": "invalid_credentials"}
    assert (
        client.post(url, headers=officer, json={"current": OFFICER[1], "new": "another long one"}).status_code
        == 204
    )
    login = {"username": OFFICER[0], "password": "another long one"}
    assert client.post("/api/auth/login", json=login).status_code == 200
