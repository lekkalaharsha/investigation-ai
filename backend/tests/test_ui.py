"""M0.3, M0.5 - the built UI in the Edge that ships with Windows (the same engine as the app window)."""

import os
import re
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from conftest import ADMIN, OFFICER, prepared_cluster
from playwright.sync_api import Page, expect, sync_playwright
from running_app import RunningApp

from app.config import UI_DIR

DATA = Path(__file__).resolve().parents[2] / "data" / "synthetic"
pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(not (UI_DIR / "index.html").exists(), reason="run `make ui` first"),
]


@pytest.fixture(scope="module")
def app(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RunningApp]:
    running = RunningApp(prepared_cluster(tmp_path_factory.mktemp("ui")))
    yield running
    running.close()


@pytest.fixture(scope="module")
def page(app: RunningApp) -> Iterator[Page]:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 1280, "height": 820})
        page.set_default_timeout(8000)
        yield page
        browser.close()


def button(page: Page, english: str) -> None:
    page.get_by_role("button", name=re.compile(re.escape(english) + "$")).click()


def fill(page: Page, **values: str) -> None:
    for name, value in values.items():
        page.locator(f"input[name={name}]:visible").fill(value)


def shot(page: Page, name: str) -> None:
    """Set UI_SHOTS to a folder to keep pictures for a visual check."""
    if folder := os.environ.get("UI_SHOTS"):
        page.screenshot(path=Path(folder) / f"{name}.png")


def log_in(page: Page, who: tuple[str, str]) -> None:
    expect(page.get_by_role("heading", name="Log in")).to_be_visible()
    fill(page, username=who[0], password=who[1])
    button(page, "Log in")
    expect(page.get_by_role("button", name=re.compile("Log out$"))).to_be_visible()


def test_first_run_to_officer_login(app: RunningApp, page: Page, tmp_path: Path) -> None:
    requests: list[str] = []
    problems: list[str] = []
    page.on("request", lambda r: requests.append(r.url))
    page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: problems.append(str(e)))
    token = app.http.headers["Authorization"].removeprefix("Bearer ")
    page.goto(f"http://127.0.0.1:{app.port}/#{token}")

    expect(page.get_by_role("heading", name="Create the first admin")).to_be_visible()
    expect(page.get_by_role("heading", name="முதல் நிர்வாகியை உருவாக்கு")).to_be_visible()
    assert page.locator('.t:not(:has([lang="ta"])), .t:not(:has([lang="en"]))').count() == 0
    shot(page, "setup")
    assert token not in page.url
    fill(page, username=ADMIN[0], password=ADMIN[1], again=ADMIN[1])
    button(page, "Create admin")

    log_in(page, ADMIN)
    fill(page, username=OFFICER[0], password=OFFICER[1])
    button(page, "Add user")
    expect(page.get_by_text(f"Added {OFFICER[0]}.")).to_be_visible()
    shot(page, "users")

    button(page, "Audit log")
    button(page, "Check the log")
    expect(page.get_by_text("entries are intact")).to_be_visible()
    shot(page, "audit")
    with page.expect_download() as d:
        button(page, "Export as CSV")
    d.value.save_as(tmp_path / "audit.csv")
    assert "user_created" in (tmp_path / "audit.csv").read_text(encoding="utf-8")

    button(page, "Log out")
    log_in(page, OFFICER)
    expect(page.get_by_text("Investigating Officer")).to_be_visible()
    expect(page.get_by_role("button", name="Audit log")).to_have_count(0)
    assert problems == []
    assert requests
    assert {re.match(r"\w+:(//[^/]+)?", u).group() for u in requests} <= {  # type: ignore[union-attr]
        f"http://127.0.0.1:{app.port}", "data:", "blob:http://127.0.0.1:" + str(app.port), "blob:"
    }  # fmt: skip


def test_lock_screen_hides_the_page_until_the_password_is_right(page: Page) -> None:
    button(page, "Lock screen")
    expect(page.get_by_role("heading", name="Screen locked")).to_be_visible()
    expect(page.get_by_role("heading", name="Cases")).to_be_hidden()
    shot(page, "lock")
    fill(page, password="wrong password")
    button(page, "Unlock")
    expect(page.get_by_role("alert")).to_contain_text("The username or password is wrong.")
    fill(page, password=OFFICER[1])
    button(page, "Unlock")
    expect(page.get_by_role("heading", name="Cases")).to_be_visible()


def test_screen_locks_by_itself_when_the_backend_says_so(app: RunningApp, page: Page) -> None:
    """The backend measures idle time (test_auth_api.py); the page has to follow without a click."""
    with page.expect_request("**/api/auth/session", timeout=15_000) as polled:
        pass
    session = polled.value.headers["x-session"]
    assert app.http.post("/auth/lock", headers={"X-Session": session}).status_code == 204
    expect(page.get_by_role("heading", name="Screen locked")).to_be_visible(timeout=15_000)
    expect(page.get_by_role("heading", name="Cases")).to_be_hidden()


def test_case_from_creation_to_confirmed_import(page: Page, tmp_path_factory: pytest.TempPathFactory) -> None:
    page.reload()
    log_in(page, OFFICER)
    folder = tmp_path_factory.mktemp("evidence") / "case A"
    shutil.copytree(DATA / "case_A", folder)
    fill(
        page, crime_no="TN/CCW/0001/2026", incident_date="2026-11-30", station="Cyber PS", district="Chennai"
    )
    button(page, "Create case")
    expect(page.get_by_role("heading", name="TN/CCW/0001/2026")).to_be_visible()
    fill(page, path=str(folder / "missing"))
    button(page, "Use this folder")
    expect(page.get_by_role("alert")).to_contain_text("The folder was not found")
    wrong = tmp_path_factory.mktemp("other")
    (wrong / "a.txt").write_text("x", encoding="utf-8")
    fill(page, path=str(wrong))
    button(page, "Use this folder")
    expect(page.get_by_text("a.txt")).to_be_visible()
    button(page, "Change folder")
    fill(page, path=str(folder))
    button(page, "Use this folder")
    expect(page.get_by_role("button", name=re.compile("Import 8 selected files$"))).to_be_enabled()
    button(page, "Edit details")
    fill(page, station="Cyber Crime PS")
    button(page, "Save details")
    expect(page.get_by_text("Cyber Crime PS, Chennai")).to_be_visible()
    expect(page.get_by_role("row", name=re.compile("scan_no_text.pdf"))).to_contain_text("Needs OCR")
    expect(page.get_by_role("row", name=re.compile("corrupt_stmt.xlsx"))).to_contain_text(
        "The file is damaged"
    )
    page.get_by_label("Record type of notes.txt").select_option("cdr")
    page.get_by_label("Import notes.txt").uncheck()
    shot(page, "inventory")
    button(page, "Import 7 selected files")
    expect(page.get_by_role("heading", name="Import summary")).to_be_visible()
    # The app imports in the background and the page follows without a click.
    expect(page.get_by_text("Waiting to be imported")).to_have_count(0, timeout=60_000)
    summary = page.locator("section", has=page.get_by_role("heading", name="Import summary"))
    expect(summary.get_by_role("row", name=re.compile("cdr_alpha.csv"))).to_contain_text(re.compile(r"\d{2}"))
    summary.scroll_into_view_if_needed()
    shot(page, "imported")
    expect(page.get_by_role("button", name=re.compile("Change folder$"))).to_have_count(0)
    page.get_by_text("Case history").click()
    expect(page.locator(".history li", has_text="Case details changed")).to_have_count(1)
    expect(page.locator(".history li", has_text="Case opened")).to_have_count(1)
    button(page, "All cases")
    expect(page.get_by_role("button", name="TN/CCW/0001/2026")).to_be_visible()
    shot(page, "cases")


def test_columns_are_chosen_and_rejected_rows_are_shown(
    page: Page, tmp_path_factory: pytest.TempPathFactory
) -> None:
    folder = tmp_path_factory.mktemp("strange")
    (folder / "calls.csv").write_text(
        "From,To,When,Secs\n6000100001,6000100002,01-09-2026 10:00:00,5\n6000100001,,01-09-2026 11:00:00,5\n",
        encoding="utf-8",
    )
    fill(
        page, crime_no="TN/CCW/0002/2026", incident_date="2026-11-30", station="Cyber PS", district="Chennai"
    )
    button(page, "Create case")
    fill(page, path=str(folder))
    button(page, "Use this folder")
    page.get_by_label("Record type of calls.csv").select_option("cdr")
    page.get_by_label("Import calls.csv").check()
    button(page, "Import 1 selected file")
    page.get_by_label("Calling number").select_option("0", timeout=30_000)
    page.get_by_label("Called number").select_option("1")
    page.get_by_label("Date and time").select_option("2")
    button(page, "Use these columns")
    page.get_by_text("1 row was not imported").click(timeout=30_000)
    expect(page.get_by_text("The called number is missing")).to_be_visible()
    shot(page, "rejected")
    button(page, "All cases")


def test_an_analysis_is_answered_with_sources_and_a_report_is_written(page: Page) -> None:
    page.get_by_role("button", name="TN/CCW/0001/2026").click()
    page.locator("select[name=tool]").select_option("rapid_transfers")
    button(page, "Run analysis")
    expect(page.locator(".talk li.assistant").last).to_contain_text("Credits that were quickly sent on")
    page.locator(".talk li.assistant summary").last.click()
    expect(page.locator(".talk li.assistant").last).to_contain_text("bank_A.csv, row")
    shot(page, "chat")
    button(page, "Create document")
    expect(page.get_by_role("button", name=re.compile(r"report_v1\.pdf"))).to_be_visible(timeout=30_000)
    with page.expect_download() as d:
        page.get_by_role("button", name=re.compile(r"report_v1\.docx")).click()
    assert d.value.suggested_filename == "report_v1.docx"
    shot(page, "documents")
    button(page, "All cases")


def test_reload_keeps_the_app_usable(page: Page) -> None:
    page.reload()
    expect(page.get_by_role("heading", name="Log in")).to_be_visible()
    log_in(page, OFFICER)
    expect(page.get_by_role("heading", name="Cases")).to_be_visible()


def test_lock_button_hides_the_page_even_if_the_backend_fails(page: Page) -> None:
    page.route("**/api/auth/lock", lambda r: r.fulfill(status=500, json={"error": "internal_error"}))
    button(page, "Lock screen")
    expect(page.get_by_role("heading", name="Screen locked")).to_be_visible()
    expect(page.get_by_role("heading", name="Cases")).to_be_hidden()
    page.unroute("**/api/auth/lock")


def test_page_locks_when_the_backend_stops_answering(page: Page) -> None:
    page.clock.install()
    page.reload()
    log_in(page, OFFICER)
    page.route("**/api/auth/session", lambda r: r.abort())
    for _ in range(4):
        page.clock.run_for(10_000)
        page.wait_for_timeout(100)
    expect(page.get_by_role("heading", name="Screen locked")).to_be_visible()
    page.unroute("**/api/auth/session")


def test_page_locks_itself_after_the_idle_time(page: Page) -> None:
    """Even if the backend were wrong about the time."""
    page.reload()
    log_in(page, OFFICER)
    page.wait_for_timeout(300)
    page.clock.run_for(29 * 60_000)
    expect(page.get_by_role("heading", name="Cases")).to_be_visible()
    page.clock.run_for(90_000)
    expect(page.get_by_role("heading", name="Screen locked")).to_be_visible()
