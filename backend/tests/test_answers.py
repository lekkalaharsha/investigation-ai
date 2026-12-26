"""Tools, templates and pipeline against the gold answers, and against a model that misbehaves."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest
from conftest import Clock
from fastapi.testclient import TestClient
from sqlalchemy import text
from test_cases_api import assign, confirm, files, new_case

from app.config import load_settings
from app.db import Database
from app.llm.pipeline import answer
from app.services.cases import as_officer
from app.services.imports import ImportService
from app.tools.base import Context
from app.tools.registry import TOOLS, run_tool

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "benchmarks" / "qa"))
from oracle_plans import PLANS  # noqa: E402

CDR = "A Party,B Party,Date,Duration\n6000100001,6000100002,01-09-2026 10:00:00,5\n"


def one_case(
    client: TestClient, officer: dict[str, str], importer: ImportService, folder: Path, crime: str
) -> str:
    folder.mkdir()
    (folder / "a.csv").write_text(CDR, encoding="utf-8")
    case_id = new_case(client, officer, crime_no=crime)
    assign(client, officer, case_id, folder)
    confirm(client, officer, case_id, [files(client, officer, case_id)["a.csv"]["id"]])
    importer.run_pending()
    return case_id


def officer_id(db: Database) -> str:
    with db.app.connect() as c:
        found = c.execute(text("SELECT id::text FROM users WHERE role = 'io'")).scalar()
    return str(found)


class FakeModel:
    name = "fake"

    def __init__(self, *replies: str) -> None:
        self.replies, self.prompts = list(replies), []

    def chat(self, system: str, user: str, schema: dict[str, Any] | None = None) -> str:
        self.prompts.append((system, user))
        return self.replies.pop(0)


@pytest.fixture
def ask(
    client: TestClient, officer: dict[str, str], importer: ImportService, db: Database, tmp_path: Path
) -> Any:
    case_id = one_case(client, officer, importer, tmp_path / "one", "1/2026")
    owner = officer_id(db)

    def run(question: str, **kw: Any) -> Any:
        with as_officer(db.app, owner) as conn:
            ctx = Context(conn, case_id, owner, load_settings().analysis)
            return answer(ctx, question, files=["a.csv"], **kw)

    return run


def test_a_model_that_invents_a_number_is_overruled(ask: Any) -> None:
    model = FakeModel(
        json.dumps({"tool": "record_count", "args": {}}),
        "There are 7 records.",
        "There are 9 records.",
    )
    got = ask("How many records?", model=model)
    assert (got.written_by, got.text) == ("template", "Matching call records: 1.")
    assert len(got.guard_failures) == 2 and got.sources[0].file == "a.csv"


def test_a_faithful_draft_is_shown(ask: Any) -> None:
    model = FakeModel(json.dumps({"tool": "record_count", "args": {}}), "There is 1 matching record.")
    got = ask("How many records?", model=model)
    assert (got.written_by, got.text) == ("model", "There is 1 matching record.")


def test_no_data_means_refusal_without_asking_the_model_to_write(ask: Any) -> None:
    model = FakeModel(json.dumps({"tool": "subscriber", "args": {"number": "6000199999"}}))
    got = ask("Who owns 6000199999?", model=model)
    assert got.refused and len(model.prompts) == 1


def test_file_names_are_not_put_in_the_planning_prompt(ask: Any) -> None:
    model = FakeModel(json.dumps({"tool": "none", "args": {}}))
    assert ask("What is in the files?", model=model).refused
    assert "a.csv" not in "".join(model.prompts[0])


def test_every_tool_reads_only_the_active_case(
    client: TestClient, officer: dict[str, str], importer: ImportService, db: Database, tmp_path: Path
) -> None:
    """Row-level security separates officers, not an officer's own cases."""
    one_case(client, officer, importer, tmp_path / "one", "1/2026")
    empty = new_case(client, officer, crime_no="2/2026")
    owner = officer_id(db)
    needed = {
        "number": "6000100001", "imei": "990000000000029", "ip": "198.51.100.7",
        "at": "2026-10-14T21:05:00", "date_from": "2026-09-01",
    }  # fmt: skip
    with as_officer(db.app, owner) as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        ctx = Context(conn, empty, owner, load_settings().analysis)
        for name, tool in TOOLS.items():
            args = {k: v for k, v in needed.items() if k in tool.args.model_fields}
            assert run_tool(ctx, name, args).rows == [], name


def test_every_gold_question_has_a_plan() -> None:
    lines = (ROOT / "data" / "synthetic" / "gold_qa.jsonl").read_text("utf-8").splitlines()
    assert {json.loads(x)["qid"].rsplit(".", 1)[0] for x in lines} <= PLANS.keys()


@pytest.mark.slow
def test_the_gold_questions_pass_every_gate_with_the_right_plans(clock: Clock, tmp_path: Path) -> None:
    import subprocess

    env_python = [sys.executable, str(ROOT / "benchmarks" / "qa" / "run_eval.py"), "--mode", "oracle"]
    done = subprocess.run(
        [*env_python, "--out", str(tmp_path / "preds.jsonl")], capture_output=True, text=True,
        encoding="utf-8", env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"}, timeout=300,
    )  # fmt: skip
    assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-2000:]
