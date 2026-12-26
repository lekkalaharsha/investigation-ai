"""M2.8, NFR-Perf - a 100,000-row call list is listed and imported within three minutes.

Needs the large synthetic file: `make data BIG=1`.
"""

import shutil
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_cases_api import assign, confirm, files, new_case

BIG = Path(__file__).resolve().parents[2] / "data" / "synthetic" / "case_perf" / "cdr_100k.csv"


@pytest.mark.skipif(not BIG.exists(), reason="run `make data BIG=1` first")
def test_a_hundred_thousand_rows_within_three_minutes(
    client: TestClient, officer: dict[str, str], tmp_path: Path, make_importer: Any
) -> None:
    from app.services.imports import read_in_child

    folder = tmp_path / "big"
    folder.mkdir()
    shutil.copy(BIG, folder)
    case_id = new_case(client, officer)
    began = time.monotonic()
    assert assign(client, officer, case_id, folder).status_code == 200
    confirm(client, officer, case_id, [files(client, officer, case_id)[BIG.name]["id"]])
    make_importer(read_in_child).run_pending()
    took = time.monotonic() - began
    (summary,) = client.get(f"/api/cases/{case_id}/imports", headers=officer).json()
    print(f"listed and imported {summary['rows_ok']} rows in {took:.1f} s")
    assert summary["status"] == "parsed" and summary["rows_ok"] > 99_000
    assert took < 180
