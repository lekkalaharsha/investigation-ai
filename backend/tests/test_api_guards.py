"""M0.3, M0.5, M0.6 - who may call what (FR-1.3, 13.3, NFR-Sec)."""

import csv
import hashlib
import io
import json
from typing import Any

import pytest
from conftest import ADMIN, PORT
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.api.security import PUBLIC_ROUTES, RequireRole
from app.core.audit_chain import GENESIS
from app.services.audit import AuditLog

UID = "3f2b8c1e-5a54-4d0e-9f43-0a1b2c3d4e5f"
Headers = dict[str, str]
CASE = "/api/cases/3f2b8c1e-5a54-4d0e-9f43-0a1b2c3d4e5f"
IO_ONLY = [
    ("GET", f"{CASE}/chat"),
    ("POST", f"{CASE}/chat"),
    ("GET", f"{CASE}/documents"),
    ("POST", f"{CASE}/documents"),
    ("GET", f"{CASE}/documents/3f2b8c1e-5a54-4d0e-9f43-0a1b2c3d4e5f"),
    ("GET", "/api/assistant"),
    ("GET", "/api/templates"),
    ("POST", "/api/templates"),
    ("POST", f"{CASE}/parse"),
    ("GET", "/api/cases"),
    ("POST", "/api/cases"),
    ("GET", CASE),
    ("PATCH", CASE),
    ("GET", f"{CASE}/history"),
    ("GET", f"{CASE}/files"),
    ("PATCH", f"{CASE}/files/3f2b8c1e-5a54-4d0e-9f43-0a1b2c3d4e5f"),
    ("POST", f"{CASE}/status"),
    ("POST", f"{CASE}/folder"),
    ("POST", f"{CASE}/scan"),
    ("GET", f"{CASE}/imports"),
    ("GET", f"{CASE}/files/3f2b8c1e-5a54-4d0e-9f43-0a1b2c3d4e5f/rejected"),
    ("POST", f"{CASE}/files/3f2b8c1e-5a54-4d0e-9f43-0a1b2c3d4e5f/mapping"),
]
ADMIN_ONLY = [
    ("GET", "/api/admin/users"),
    ("POST", "/api/admin/users"),
    ("POST", "/api/admin/users/3f2b8c1e-5a54-4d0e-9f43-0a1b2c3d4e5f/reset-lockout"),
    ("GET", "/api/admin/audit"),
    ("GET", "/api/admin/audit/verify"),
    ("GET", "/api/admin/audit/export"),
    ("POST", "/api/admin/anonymised-export"),
]


def all_routes(client: TestClient) -> list[APIRoute]:
    def walk(routes: list[Any]) -> list[APIRoute]:
        found: list[APIRoute] = []
        for r in routes:
            if isinstance(r, APIRoute):
                found.append(r)
            elif hasattr(r, "original_router"):  # how this FastAPI version keeps an included router
                found += walk(r.original_router.routes)
            else:
                raise AssertionError(f"unknown kind of route: {r!r}")
        return found

    app = client.app
    assert isinstance(app, FastAPI)
    return walk(app.routes)


def roles_of(route: APIRoute) -> set[str] | None:
    guards = [d.call for d in route.dependant.dependencies if isinstance(d.call, RequireRole)]
    return set(guards[0].roles) if guards else None


@pytest.mark.parametrize(("method", "path"), IO_ONLY)
def test_admin_cannot_chat_parse_or_generate(
    client: TestClient, admin: Headers, method: str, path: str
) -> None:
    r = client.request(method, path, headers=admin)
    assert (r.status_code, r.json()) == (403, {"error": "role_not_allowed"})


@pytest.mark.parametrize(("method", "path"), ADMIN_ONLY)
def test_officer_cannot_use_admin_routes(
    client: TestClient, officer: Headers, method: str, path: str
) -> None:
    r = client.request(method, path, headers=officer)
    assert (r.status_code, r.json()) == (403, {"error": "role_not_allowed"})


def test_a_locked_session_opens_nothing(client: TestClient, admin: Headers, officer: Headers) -> None:
    allowed = {"/auth/session", "/auth/unlock", "/auth/logout"}
    checked = 0
    for who, role in ((admin, "admin"), (officer, "io")):
        assert client.post("/api/auth/lock", headers=who).status_code == 204
        for route in all_routes(client):
            path = route.path.removeprefix("/api")
            if role not in (roles_of(route) or set()) or path in allowed:
                continue
            url = "/api" + path.replace("{user_id}", UID).replace("{case_id}", UID).replace(
                "{file_id}", UID
            ).replace("{document_id}", UID)
            r = client.request(sorted(route.methods)[0], url, headers=who, json={})
            assert (r.status_code, r.json()) == (423, {"error": "session_locked"}), path
            checked += 1
    assert checked > 8


def test_the_export_can_be_checked_without_the_app(client: TestClient, admin: Headers) -> None:
    client.post("/api/auth/login", json={"username": "nobody", "password": "wrong wrong"})
    rows = list(csv.DictReader(io.StringIO(client.get("/api/admin/audit/export", headers=admin).text)))
    previous = GENESIS
    for x in rows:
        assert x["prev_hash"] == previous
        body: dict[str, Any] = {k: v or None for k, v in x.items() if k != "hash"}
        body |= {"seq": int(x["seq"]), "payload": json.loads(x["payload"])}
        packed = json.dumps(body, sort_keys=True, separators=(",", ":"))
        assert hashlib.sha256(packed.encode("ascii")).hexdigest() == x["hash"]
        previous = x["hash"]
    assert any(x["payload"] != "{}" for x in rows)


def test_every_route_has_a_role_guard_or_is_listed_as_public(client: TestClient) -> None:
    routes = all_routes(client)
    assert len(routes) > 10
    unguarded = {(m, r.path) for r in routes if roles_of(r) is None for m in r.methods}
    assert unguarded == PUBLIC_ROUTES


def test_the_lists_above_cover_every_single_role_route(client: TestClient) -> None:
    by_role: dict[str, int] = {"io": 0, "admin": 0}
    for r in all_routes(client):
        roles = roles_of(r)
        if roles is not None and len(roles) == 1:
            by_role[roles.pop()] += 1
    assert by_role == {"io": len(IO_ONLY), "admin": len(ADMIN_ONLY)}


def test_every_guarded_route_needs_a_login(client: TestClient) -> None:
    checked = 0
    for route in all_routes(client):
        for m in route.methods:
            if (m, route.path) not in PUBLIC_ROUTES:
                path = route.path.replace("{case_id}", "x").replace("{user_id}", "x")
                assert client.request(m, path).status_code == 401, route.path
                checked += 1
    assert checked > 10


@pytest.mark.parametrize("token", ["", "Bearer wrong", "Bearer ", "Basic launch-token-for-tests"])
def test_launch_token_is_required(client: TestClient, token: str) -> None:
    r = client.get("/api/setup", headers={"Authorization": token})
    assert (r.status_code, r.json()) == (401, {"error": "bad_launch_token"})


@pytest.mark.parametrize(
    "host", ["evil.example", f"localhost:{PORT}", "127.0.0.1", f"127.0.0.1:{PORT + 1}", ""]
)
def test_wrong_host_is_refused(client: TestClient, host: str) -> None:
    r = client.get("/api/setup", headers={"Host": host})
    assert (r.status_code, r.json()) == (403, {"error": "bad_host"})


@pytest.mark.parametrize("origin", ["https://evil.example", "null", f"http://localhost:{PORT}"])
def test_foreign_origin_is_refused(client: TestClient, origin: str) -> None:
    r = client.get("/api/setup", headers={"Origin": origin})
    assert (r.status_code, r.json()) == (403, {"error": "bad_origin"})


def test_own_origin_is_accepted(client: TestClient) -> None:
    assert client.get("/api/setup", headers={"Origin": f"http://127.0.0.1:{PORT}"}).status_code == 200


def test_another_machine_is_refused(client: TestClient) -> None:
    other = TestClient(
        client.app, base_url=str(client.base_url), client=("192.168.1.20", 5000), headers=client.headers
    )
    r = other.get("/api/setup")
    assert (r.status_code, r.json()) == (403, {"error": "not_local"})


def test_api_documentation_pages_are_off(client: TestClient) -> None:
    # They load scripts from a public CDN.
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404


def test_responses_forbid_outside_content_and_caching(client: TestClient) -> None:
    h = client.get("/api/setup").headers
    assert "default-src 'self'" in h["content-security-policy"]
    assert h["cache-control"] == "no-store"
    assert h["x-content-type-options"] == "nosniff"


def test_validation_errors_do_not_echo_the_input(client: TestClient) -> None:
    r = client.post("/api/auth/login", json={"username": "x", "pasword": "my secret phrase"})
    assert r.status_code == 422
    assert "secret" not in r.text


def test_admin_can_view_verify_and_export_the_audit_log(client: TestClient, admin: Headers) -> None:
    entries = client.get("/api/admin/audit", headers=admin).json()
    assert [e["action"] for e in entries] == ["login_ok", "admin_created"]
    assert entries[0]["computer_name"] == "PC-TEST"
    assert client.get("/api/admin/audit/verify", headers=admin).json() == {
        "ok": True,
        "rows": 2,
        "problem": None,
    }
    r = client.get("/api/admin/audit/export", headers=admin)
    assert r.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(r.text)))
    # the export itself is logged first (FR-13.1), so it is also part of the file
    assert [x["action"] for x in rows] == ["admin_created", "login_ok", "audit_exported"]
    assert all(len(x["hash"]) == 64 for x in rows)


def test_no_export_leaves_without_an_audit_entry(
    client: TestClient, admin: Headers, audit: AuditLog, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*a: object, **k: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(audit, "append", broken)
    r = client.get("/api/admin/audit/export", headers=admin)
    assert (r.status_code, r.json()) == (500, {"error": "internal_error"})


def test_new_user_input_is_checked(client: TestClient, admin: Headers) -> None:
    def add(**change: str) -> tuple[int, str]:
        body = {"username": "io.two", "password": "a long officer phrase", "role": "io", **change}
        r = client.post("/api/admin/users", headers=admin, json=body)
        return r.status_code, r.json().get("error", "")

    assert add(role="superadmin") == (422, "invalid_request")
    assert add(username="a b") == (422, "username_format")
    assert add(username=ADMIN[0].upper()) == (409, "username_taken")
    assert add() == (201, "")
