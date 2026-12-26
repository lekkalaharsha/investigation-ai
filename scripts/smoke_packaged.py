#!/usr/bin/env python3
"""End-to-end check of the packaged app on synthetic data, in a temporary data folder.

  python scripts/smoke_packaged.py dist/InvestigationAI/InvestigationAI.exe
"""

import json
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

CASE = Path(__file__).resolve().parents[1] / "data" / "synthetic" / "case_A"


def wait(what: str, check, seconds: int = 120):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if found := check():
            return found
        time.sleep(0.5)
    raise SystemExit(f"FAIL: timed out waiting for {what}")


def ok(response: httpx.Response) -> httpx.Response:
    if response.status_code >= 300:
        raise SystemExit(f"FAIL: {response.request.method} {response.request.url.path} -> {response.status_code} {response.text}")
    return response


def main() -> int:
    exe = Path(sys.argv[1]).resolve()
    work = Path(tempfile.mkdtemp(prefix="iai-smoke-"))
    ready = work / "ready.json"
    evidence = Path(shutil.copytree(CASE, work / "evidence"))
    password = secrets.token_urlsafe(16)
    app = subprocess.Popen([str(exe), "--headless", str(ready), "--data-dir", str(work / "data")], cwd=work)
    try:
        wait("start", lambda: ready.exists() or app.poll() is not None)
        if app.poll() is not None:
            raise SystemExit(f"FAIL: the app ended with {app.returncode}")
        time.sleep(0.5)
        info = json.loads(ready.read_text())
        http = httpx.Client(
            base_url=f"http://127.0.0.1:{info['port']}/api",
            headers={"Authorization": f"Bearer {info['launch_token']}"},
            timeout=60,
            trust_env=False,
        )

        def login(user: str) -> dict[str, str]:
            return {"X-Session": ok(http.post("/auth/login", json={"username": user, "password": password})).json()["session"]}

        ok(http.post("/setup/admin", json={"username": "smoke.admin", "password": password}))
        ok(http.post("/admin/users", headers=login("smoke.admin"), json={"username": "smoke.io", "password": password, "role": "io"}))
        io = login("smoke.io")
        case = {"crime_no": "SMOKE/1", "incident_date": "2026-09-01", "station": "S", "district": "D"}
        case_id = ok(http.post("/cases", headers=io, json=case)).json()["id"]
        ok(http.post(f"/cases/{case_id}/folder", headers=io, json={"path": str(evidence)}))
        found = ok(http.get(f"/cases/{case_id}/files", headers=io)).json()
        wanted = [f["id"] for f in found if f["status"] == "ready"]
        ok(http.post(f"/cases/{case_id}/parse", headers=io, json={"file_ids": wanted}))
        imported = wait(
            "import",
            lambda: (s := ok(http.get(f"/cases/{case_id}/imports", headers=io)).json()) and len(s) == len(wanted) and not any(f["status"] == "queued" for f in s) and s,
        )
        print("imported files:", sum(f["status"] == "parsed" for f in imported), "of", len(wanted))
        for f in imported:
            if f["status"] != "parsed":
                print("  not imported:", f["rel_path"], f["reason"])
        answer = ok(http.post(f"/cases/{case_id}/chat", headers=io, json={"tool": "rapid_transfers"})).json()
        if answer["meta"]["refused"] or not answer["meta"]["sources"]:
            raise SystemExit("FAIL: no analysis result: " + answer["body"])
        print("analysis:", answer["body"].splitlines()[0])
        made = ok(http.post(f"/cases/{case_id}/documents", headers=io, json={"kind": "report"})).json()["documents"]
        for d in made:
            data = ok(http.get(f"/cases/{case_id}/documents/{d['id']}", headers=io)).content
            print("document:", d["format"], len(data), "bytes")
        if not ok(http.get("/admin/audit/verify", headers=login("smoke.admin"))).json()["ok"]:
            raise SystemExit("FAIL: audit chain")
        print("PASS")
        return 0
    finally:
        ready.unlink(missing_ok=True)
        try:
            app.wait(40)
        except subprocess.TimeoutExpired:
            app.kill()
        print("work folder:", work)


if __name__ == "__main__":
    raise SystemExit(main())
