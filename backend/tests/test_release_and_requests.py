"""Model release check (FR-15.9), documents asked for in chat (FR-12.1) and no training on case data (FR-15.6)."""

import re
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.llm.host import verified_model
from app.llm.intent import document_request

ROOT = Path(__file__).resolve().parents[2]


def manifest(folder: Path) -> None:
    subprocess.run([sys.executable, str(ROOT / "scripts" / "model_manifest.py"), str(folder)], check=True)


def test_a_model_starts_only_if_it_matches_its_manifest(tmp_path: Path) -> None:
    for part in ("m-00001-of-00002.gguf", "m-00002-of-00002.gguf"):
        (tmp_path / part).write_bytes(part.encode())
    assert verified_model(tmp_path) is None  # nothing says what these files should be
    manifest(tmp_path)
    found = verified_model(tmp_path)
    assert found is not None and found[0].name == "m-00001-of-00002.gguf"
    assert re.fullmatch(r"m-00001-of-00002:[0-9a-f]{16}", found[1])
    (tmp_path / "m-00002-of-00002.gguf").write_bytes(b"swapped")
    assert verified_model(tmp_path) is None
    manifest(tmp_path)
    (tmp_path / "extra.gguf").write_bytes(b"not listed")
    assert verified_model(tmp_path) is None


@pytest.mark.parametrize(
    ("question", "kind", "addressee"),
    [
        ("generate notice to Airtel", "letter", "Airtel"),
        ("Draft an email to the Nodal Officer, Bank B.", "email", "the Nodal Officer, Bank B"),
        ("prepare the investigation report", "report", ""),
        ("Airtel-க்கு ஒரு கடிதம் தயார் செய்யவும்", "letter", ""),
        ("அறிக்கை உருவாக்கு", "report", ""),
    ],
)
def test_a_request_for_a_document_is_recognised(question: str, kind: str, addressee: str) -> None:
    assert document_request(question) == {"kind": kind, "addressee": addressee}


@pytest.mark.parametrize(
    "question",
    [
        "How many calls in the report from Airtel?",
        "Is there an email address for the suspect?",
        "Who sent the letter?",
        "What did the bank report on 2026-10-05?",
    ],
)
def test_a_question_that_mentions_a_document_is_still_a_question(question: str) -> None:
    assert document_request(question) is None


def test_asking_in_chat_opens_the_document_form_without_a_model(client: TestClient, officer: dict) -> None:
    from test_cases_api import new_case

    case_id = new_case(client, officer)
    r = client.post(
        f"/api/cases/{case_id}/chat", headers=officer, json={"question": "generate notice to Airtel"}
    )
    meta = r.json()["meta"]
    assert meta["document"] == {"kind": "letter", "addressee": "Airtel"}
    assert meta["refused"] is False and meta["sources"] == []
    assert client.get(f"/api/cases/{case_id}/documents", headers=officer).json() == []  # nothing yet


def test_nothing_in_the_app_can_train_on_case_data() -> None:
    code = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "backend" / "app").rglob("*.py"))
    project = (ROOT / "backend" / "pyproject.toml").read_text(encoding="utf-8")
    assert not re.search(r"fine[_-]?tun|finetun|\.train\(|save_pretrained|training_data", code, re.I)
    assert not re.search(r"torch|transformers|peft|unsloth|datasets", project, re.I)


def test_the_packaged_app_reads_evidence_with_its_own_reader(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.parsers import child

    assert child.reader_command() == [sys.executable, "-m", "app.parsers.child"]
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\Apps\InvestigationAI\InvestigationAI.exe")
    assert child.reader_command() == [r"C:\Apps\InvestigationAI\InvestigationAI-reader.exe"]
