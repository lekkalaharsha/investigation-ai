#!/usr/bin/env python3
"""Ask the gold questions through the real import and answer pipeline, then score (FR-15.11).

  --mode oracle   plans from oracle_plans.py, answers from templates (no model needed)
  --mode llm      a model plans and words the answers (--server-url, or --llama-bin with --model-file)

The database is the bundled PostgreSQL (Windows) or a running local server (--pg-port, for Linux).
Synthetic data only.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(Path(__file__).resolve().parent)]

from sqlalchemy import text  # noqa: E402

from app.config import load_settings, pg_bin_dir  # noqa: E402
from app.db import Database  # noqa: E402
from app.llm.client import LlamaClient, Model, ModelError  # noqa: E402
from app.llm.pipeline import Answer, answer  # noqa: E402
from app.llm.plan import shown
from app.llm.server import LlamaServer  # noqa: E402
from app.pg.external import ExternalPostgres  # noqa: E402
from app.pg.manager import EmbeddedPostgres  # noqa: E402
from app.services.audit import AuditLog  # noqa: E402
from app.services.auth import AuthService, Principal  # noqa: E402
from app.services.cases import CaseService, as_officer  # noqa: E402
from app.services.imports import ImportService, read_in_child  # noqa: E402
from app.tools.base import Context  # noqa: E402
from oracle_plans import plan_for  # noqa: E402

CASES = {"A": "TN/CCW/0001/2026", "B": "TN/CCW/0002/2026"}
PASSWORD = "synthetic-eval-only-1"


def load_cases(db: Database, work: Path, data: Path) -> tuple[Principal, dict[str, str]]:
    """Creates one officer and the two synthetic cases, and imports their folders."""
    settings = load_settings()
    audit = AuditLog(db.audit, head_file=work / "audit_head.json", computer_name="eval")
    auth = AuthService(db.app, audit, settings.app, computer_name="eval")
    auth.create_first_admin("eval_admin", PASSWORD)
    admin = auth.login("eval_admin", PASSWORD)[1]
    auth.create_user(admin, "eval_io", PASSWORD, "io")
    officer = auth.login("eval_io", PASSWORD)[1]
    cases = CaseService(db.app, audit, work / "app")
    imports = ImportService(db.app, audit, work / "app", read=read_in_child)
    ids = {}
    for letter, crime_no in CASES.items():
        case_id = cases.create(
            officer,
            {"crime_no": crime_no, "incident_date": date(2026, 11, 30), "station": "Cyber PS", "district": "Chennai", "description": ""},
        )
        cases.assign_folder(officer, case_id, str(data / f"case_{letter}"))
        ready = [f["id"] for f in cases.files(officer, case_id) if f["status"] == "ready" and not f["same_as"]]
        cases.confirm_parse(officer, case_id, ready)
        ids[letter] = case_id
    imports.run_pending()
    return officer, ids


def as_prediction(qid: str, got: Answer, letters: dict[str, str]) -> dict:
    cites = [
        {"case": letters[r.case_id], "file": r.file, ("page" if r.page else "row"): r.page or r.row}
        for r in got.sources
    ]
    return {
        "qid": qid, "answer": got.text, "citations": cites, "refused": got.refused, "tool": got.tool,
        "args": got.args, "written_by": got.written_by, "guard_failures": got.guard_failures,
    }  # fmt: skip


def ask_all(db: Database, officer: Principal, ids: dict[str, str], questions: list[dict], model: Model | None,
            oracle: bool) -> list[dict]:  # fmt: skip
    rules = load_settings().analysis
    letters = {v: k for k, v in ids.items()}
    previous: dict[str, dict] = {}
    out = []
    for q in questions:
        case_id = ids[q["case"]]
        began = time.monotonic()
        with as_officer(db.app, officer.user_id) as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            names = list(conn.execute(
                text("SELECT rel_path FROM files WHERE case_id = CAST(:c AS uuid)"), {"c": case_id}).scalars())  # fmt: skip
            ctx = Context(conn, case_id, officer.user_id, rules)
            try:
                got = answer(
                    ctx, q["text"], model=model, files=names, previous=previous.get(q.get("conv") or ""),
                    plan=plan_for(q["qid"]) if oracle else None,  # the app detects the language itself
                )  # fmt: skip
            except ModelError as e:
                got = Answer(f"model error: {e}", False, q["lang"])
        if q.get("conv") and got.tool:
            previous[q["conv"]] = {"tool": got.tool, "args": got.args, "shown": shown(got.text)}
        out.append(as_prediction(q["qid"], got, letters) | {"seconds": round(time.monotonic() - began, 2)})
        print(f"{len(out):3}/{len(questions)} {q['qid']:28} {got.tool or '-':20} {out[-1]['seconds']:6.2f}s", flush=True)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["oracle", "llm"], default="oracle")
    ap.add_argument("--data", type=Path, default=ROOT / "data" / "synthetic")
    ap.add_argument("--questions", type=Path, help="default: gold_qa.jsonl in --data")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "synthetic" / "preds.jsonl")
    ap.add_argument("--server-url", help="a llama-server already running on this computer")
    ap.add_argument("--llama-bin", type=Path)
    ap.add_argument("--model-file", type=Path)
    ap.add_argument("--gpu-layers", type=int, default=0)
    ap.add_argument("--pg-port", type=int, help="use a running local PostgreSQL 16 on this port")
    ap.add_argument("--pg-user", default="postgres")
    a = ap.parse_args()

    questions = [json.loads(x) for x in (a.questions or a.data / "gold_qa.jsonl").read_text("utf-8").splitlines() if x]
    server = model = None
    if a.mode == "llm":
        if a.server_url:
            model = LlamaClient(a.server_url, "external")
        elif a.llama_bin and a.model_file:
            server = LlamaServer(a.llama_bin, a.model_file, gpu_layers=a.gpu_layers)
            model = server.wait_until_ready(600)
        else:
            ap.error("--mode llm needs --server-url, or --llama-bin and --model-file")

    with tempfile.TemporaryDirectory(prefix="iai-eval-", ignore_cleanup_errors=True) as tmp:
        work = Path(tmp)
        if a.pg_port:
            pg: EmbeddedPostgres = ExternalPostgres("127.0.0.1", a.pg_port, a.pg_user, os.environ["PGPASSWORD_EVAL"])
        else:
            pg = EmbeddedPostgres(work / "db", pg_bin_dir())
        pg.start()
        try:
            db = Database(pg)
            db.migrate()
            officer, ids = load_cases(db, work, a.data.resolve())
            preds = ask_all(db, officer, ids, questions, model, a.mode == "oracle")
            db.close()
        finally:
            pg.stop()
            if server:
                server.stop()

    a.out.write_text("".join(json.dumps(p, ensure_ascii=False, default=str) + "\n" for p in preds), "utf-8")
    seconds = sorted(p["seconds"] for p in preds)
    print(f"mode={a.mode} model={getattr(model, 'name', None)} questions={len(preds)}")
    print(f"latency p50={seconds[len(seconds) // 2]:.2f}s p95={seconds[int(len(seconds) * 0.95)]:.2f}s")
    print(f"written by model: {sum(p['written_by'] == 'model' for p in preds)}; "
          f"drafts rejected by guard: {sum(bool(p['guard_failures']) for p in preds)}")  # fmt: skip
    scorer = [sys.executable, str(ROOT / "benchmarks" / "qa" / "score_qa.py"),
              "--gold", str(a.questions or a.data / "gold_qa.jsonl"), "--truth", str(a.data / "truth"),
              "--pred", str(a.out), "--gate", "--show", "40"]  # fmt: skip
    return subprocess.call(scorer)  # noqa: S603 - our own scorer


if __name__ == "__main__":
    sys.exit(main())
