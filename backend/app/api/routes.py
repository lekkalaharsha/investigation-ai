"""HTTP routes of the foundation: setup, login, lock, users and the audit log."""

import csv
import io
import json
from base64 import b64decode
from collections.abc import Iterator
from dataclasses import asdict
from datetime import UTC
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import Field

from app.api.deps import Admin, Anyone, AnyoneEvenLocked, Audit, Auth, Body, Chat, Documents, Officer
from app.core.errors import AppError
from app.services import anonymise
from app.tools.registry import TOOLS

router = APIRouter(prefix="/api")


class Credentials(Body):
    username: str = Field(max_length=200)
    password: str = Field(max_length=1000)


class NewUser(Credentials):
    role: Literal["io", "admin"]


class Password(Body):
    password: str = Field(max_length=1000)


# -- first run and login ----------------------------------------------------------------------------


@router.get("/setup")
def setup_state(auth: Auth) -> dict[str, bool]:
    return {"needed": auth.setup_needed()}


@router.post("/setup/admin", status_code=201)
def setup_admin(body: Credentials, auth: Auth) -> dict[str, bool]:
    auth.create_first_admin(body.username, body.password)
    return {"created": True}


@router.post("/auth/login")
def login(body: Credentials, auth: Auth) -> dict[str, str]:
    token, who = auth.login(body.username, body.password)
    return {"session": token, "username": who.username, "role": who.role}


@router.get("/auth/session")
def session_state(who: AnyoneEvenLocked, auth: Auth) -> dict[str, Any]:
    return {
        "username": who.username,
        "role": who.role,
        "locked": who.locked,
        "idle_minutes": int(auth.idle_limit.total_seconds() // 60),
    }


@router.post("/auth/activity", status_code=204)
def activity(who: Anyone) -> None:
    """The officer used the mouse or keyboard."""


@router.post("/auth/lock", status_code=204)
def lock(who: Anyone, auth: Auth) -> None:
    auth.lock(who)


@router.post("/auth/unlock", status_code=204)
def unlock(body: Password, who: AnyoneEvenLocked, auth: Auth) -> None:
    auth.unlock(who, body.password)


@router.post("/auth/logout", status_code=204)
def logout(who: AnyoneEvenLocked, auth: Auth) -> None:
    auth.logout(who)


class PasswordChange(Body):
    current: str = Field(max_length=1000)
    new: str = Field(max_length=1000)


@router.post("/auth/password", status_code=204)
def change_password(body: PasswordChange, who: Anyone, auth: Auth) -> None:
    auth.change_password(who, body.current, body.new)


# -- assistant and templates (officers) -------------------------------------------------------------


@router.get("/assistant")
def assistant(who: Officer, chat: Chat, request: Request) -> dict[str, Any]:
    """Whether a model is running, and the analyses that can be picked without one."""
    host = request.app.state.model_host
    tools = [
        {"name": name, "about": tool.about, "fields": list(tool.args.model_fields)}
        for name, tool in TOOLS.items()
    ]
    return {"model": host.state if host else "absent", "release": chat.model()[1], "tools": tools}


class Template(Body):
    name: str = Field(min_length=1, max_length=100)
    kind: Literal["report", "letter", "email"]
    content_base64: str = Field(max_length=3_000_000)


@router.get("/templates")
def templates(who: Officer, documents: Documents) -> list[dict[str, Any]]:
    return documents.templates(who)


@router.post("/templates", status_code=201)
def save_template(body: Template, who: Officer, documents: Documents) -> dict[str, str]:
    try:
        content = b64decode(body.content_base64, validate=True)
    except ValueError as e:
        raise AppError(422, "bad_template") from e
    return {"id": documents.save_template(who, body.name, body.kind, content)}


# -- admin ------------------------------------------------------------------------------------------


@router.get("/admin/users")
def users(who: Admin, auth: Auth) -> list[dict[str, Any]]:
    return auth.list_users()


@router.post("/admin/users", status_code=201)
def add_user(body: NewUser, who: Admin, auth: Auth) -> dict[str, str]:
    return {"id": auth.create_user(who, body.username, body.password, body.role)}


@router.post("/admin/users/{user_id}/reset-lockout", status_code=204)
def reset_lockout(user_id: UUID, who: Admin, auth: Auth) -> None:
    auth.reset_lockout(who, str(user_id))


@router.get("/admin/audit")
def audit_page(
    who: Admin, audit: Audit, before: int | None = None, limit: Annotated[int, Query(ge=1, le=500)] = 100
) -> list[dict[str, Any]]:
    return [asdict(r) for r in audit.page(limit, before)]


@router.post("/admin/anonymised-export")
def anonymised_export(who: Admin, audit: Audit, request: Request) -> Response:
    filename, data = anonymise.export(request.app.state.engine, audit, who)
    headers = {"Content-Disposition": f'attachment; filename="{filename}"'}
    return Response(data, media_type="application/zip", headers=headers)


@router.get("/admin/audit/verify")
def audit_verify(who: Admin, audit: Audit) -> dict[str, Any]:
    return asdict(audit.verify())


@router.get("/admin/audit/export")
def audit_export(who: Admin, audit: Audit) -> Response:
    # Logged before the first byte leaves: a cancelled download must not go unrecorded.
    audit.append("audit_exported", user_id=who.user_id)
    entries = audit.oldest_first()

    def lines() -> Iterator[str]:
        buffer = io.StringIO()
        writer: csv.DictWriter[str] | None = None
        for r in entries:
            # Written exactly as it was hashed, so the chain can be checked without this app.
            row = asdict(r) | {
                "ts": r.ts.astimezone(UTC).isoformat(timespec="microseconds"),
                "payload": json.dumps(dict(r.payload), sort_keys=True),
            }
            if writer is None:
                writer = csv.DictWriter(buffer, row.keys())
                writer.writeheader()
            writer.writerow(row)
            yield buffer.getvalue()
            buffer.seek(0)
            buffer.truncate()

    return StreamingResponse(
        lines(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="audit_log.csv"'},
    )
