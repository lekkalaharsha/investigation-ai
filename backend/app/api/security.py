"""Who may talk to the API: this computer, this window, a logged-in user, with the right role."""

import hmac
from typing import Annotated

from fastapi import Header, Request
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import AppError
from app.netguard import is_loopback
from app.services.auth import AuthService, Principal

# Everything else must carry a RequireRole dependency (tests/test_api_guards.py checks every route).
PUBLIC_ROUTES = {("GET", "/api/setup"), ("POST", "/api/setup/admin"), ("POST", "/api/auth/login")}

_CSP = (
    "default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'none';"
    " frame-ancestors 'none'"
)


class LocalOnly:
    """Refuses other machines, other web pages (DNS rebinding, CSRF) and callers without the launch token."""

    def __init__(self, app: ASGIApp, *, port: int, launch_token: str) -> None:
        self._app = app
        self._host = f"127.0.0.1:{port}"
        self._bearer = f"Bearer {launch_token}".encode()

    def _problem(self, scope: Scope) -> tuple[int, str] | None:
        headers = Headers(scope=scope)
        client = scope.get("client")
        if not client or not is_loopback(client[0]):
            return 403, "not_local"
        if headers.get("host") != self._host:
            return 403, "bad_host"
        if headers.get("origin") not in (None, f"http://{self._host}"):
            return 403, "bad_origin"
        given = headers.get("authorization", "").encode("utf-8", "replace")
        # The page itself holds no data; the token arrives in its address and is needed for every API call.
        if scope["path"].startswith("/api") and not hmac.compare_digest(given, self._bearer):
            return 401, "bad_launch_token"
        return None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self._app(scope, receive, send)
            return
        if scope["type"] != "http":
            return  # no websockets

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                h = MutableHeaders(scope=message)
                h["Content-Security-Policy"] = _CSP
                h["X-Content-Type-Options"] = "nosniff"
                h["Referrer-Policy"] = "no-referrer"
                h["Cache-Control"] = "no-store"
            await send(message)

        problem = self._problem(scope)
        if problem:
            await JSONResponse({"error": problem[1]}, problem[0])(scope, receive, send_with_headers)
        else:
            await self._app(scope, receive, send_with_headers)


class RequireRole:
    """Route dependency: a live, unlocked session whose user has one of the roles (FR-1.3)."""

    def __init__(self, *roles: str, allow_locked: bool = False, touch: bool = True) -> None:
        self.roles = roles
        self._allow_locked = allow_locked
        self._touch = touch

    def __call__(self, request: Request, x_session: Annotated[str, Header()] = "") -> Principal:
        auth: AuthService = request.app.state.auth
        principal = auth.authenticate(x_session, touch=self._touch)
        if principal.role not in self.roles:
            raise AppError(403, "role_not_allowed")
        if principal.locked and not self._allow_locked:
            raise AppError(423, "session_locked")
        return principal
