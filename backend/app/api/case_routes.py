"""HTTP routes for cases and their evidence. Officers only: an admin can never reach case data (FR-1.3)."""

from datetime import date
from typing import Any, Literal
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Response
from pydantic import Field

from app.api.deps import Body, Cases, Chat, Documents, Imports, Officer

router = APIRouter(prefix="/api/cases")


class NewCase(Body):
    crime_no: str = Field(max_length=100)
    incident_date: date
    station: str = Field(max_length=200)
    district: str = Field(max_length=200)
    description: str = Field(default="", max_length=10_000)


class CaseChanges(Body):
    crime_no: str = Field(default="", max_length=100)
    incident_date: date = date.min
    station: str = Field(default="", max_length=200)
    district: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=10_000)


class Status(Body):
    status: Literal["open", "closed"]


class Folder(Body):
    path: str = Field(min_length=1, max_length=4000)


class CorrectedType(Body):
    record_type: Literal["cdr", "ipdr", "caf", "bank", "other"]


class Selection(Body):
    file_ids: list[UUID] = Field(max_length=5000)


@router.get("")
def list_cases(who: Officer, cases: Cases) -> list[dict[str, Any]]:
    return cases.list_cases(who)


@router.post("", status_code=201)
def create_case(body: NewCase, who: Officer, cases: Cases) -> dict[str, str]:
    return {"id": cases.create(who, body.model_dump())}


@router.get("/{case_id}")
def open_case(case_id: UUID, who: Officer, cases: Cases, reload: bool = False) -> dict[str, Any]:
    return cases.open_case(who, str(case_id), reload=reload)


@router.patch("/{case_id}", status_code=204)
def update_case(case_id: UUID, body: CaseChanges, who: Officer, cases: Cases) -> None:
    cases.update(who, str(case_id), body.model_dump(exclude_unset=True))


@router.post("/{case_id}/status", status_code=204)
def set_status(case_id: UUID, body: Status, who: Officer, cases: Cases) -> None:
    cases.set_status(who, str(case_id), body.status)


@router.get("/{case_id}/history")
def history(case_id: UUID, who: Officer, cases: Cases) -> list[dict[str, Any]]:
    return cases.history(who, str(case_id))


@router.post("/{case_id}/folder")
def assign_folder(case_id: UUID, body: Folder, who: Officer, cases: Cases) -> dict[str, int]:
    return cases.assign_folder(who, str(case_id), body.path)


@router.post("/{case_id}/scan")
def scan(case_id: UUID, who: Officer, cases: Cases) -> dict[str, int]:
    return cases.scan(who, str(case_id))


@router.get("/{case_id}/files")
def files(case_id: UUID, who: Officer, cases: Cases) -> list[dict[str, Any]]:
    return cases.files(who, str(case_id))


@router.patch("/{case_id}/files/{file_id}", status_code=204)
def correct_type(case_id: UUID, file_id: UUID, body: CorrectedType, who: Officer, cases: Cases) -> None:
    cases.correct_type(who, str(case_id), str(file_id), body.record_type)


@router.post("/{case_id}/parse", status_code=202)
def confirm_parse(case_id: UUID, body: Selection, who: Officer, cases: Cases) -> dict[str, str]:
    return {"job_id": cases.confirm_parse(who, str(case_id), [str(i) for i in body.file_ids])}


class Columns(Body):
    mapping: dict[str, int] = Field(max_length=40)


@router.get("/{case_id}/imports")
def import_summary(case_id: UUID, who: Officer, imports: Imports) -> list[dict[str, Any]]:
    return imports.summary(who, str(case_id))


@router.get("/{case_id}/files/{file_id}/rejected")
def rejected_rows(case_id: UUID, file_id: UUID, who: Officer, imports: Imports) -> list[dict[str, Any]]:
    return imports.rejected(who, str(case_id), str(file_id))


@router.post("/{case_id}/files/{file_id}/mapping", status_code=202)
def confirm_columns(
    case_id: UUID, file_id: UUID, body: Columns, who: Officer, imports: Imports
) -> dict[str, str]:
    return {"job_id": imports.confirm_columns(who, str(case_id), str(file_id), body.mapping)}


# -- chat -------------------------------------------------------------------------------------------


class Question(Body):
    question: str = Field(default="", max_length=2000)
    tool: str | None = Field(default=None, max_length=40)  # an analysis picked directly, without a model
    args: dict[str, str | int | float | bool] = Field(default_factory=dict, max_length=12)
    language: Literal["en", "ta"] | None = None


@router.get("/{case_id}/chat")
def chat_history(case_id: UUID, who: Officer, chat: Chat) -> list[dict[str, Any]]:
    return chat.history(who, str(case_id))


@router.post("/{case_id}/chat")
def ask(case_id: UUID, body: Question, who: Officer, chat: Chat) -> dict[str, Any]:
    plan = {"tool": body.tool, "args": body.args} if body.tool else None
    return chat.ask(who, str(case_id), body.question, plan=plan, language=body.language)


# -- documents --------------------------------------------------------------------------------------


class Generate(Body):
    kind: Literal["report", "letter", "email"]
    template_id: UUID | None = None
    fields: dict[str, str] = Field(default_factory=dict, max_length=40)


@router.get("/{case_id}/documents")
def list_documents(case_id: UUID, who: Officer, documents: Documents) -> list[dict[str, Any]]:
    return documents.listing(who, str(case_id))


@router.post("/{case_id}/documents")
def generate_document(case_id: UUID, body: Generate, who: Officer, documents: Documents) -> dict[str, Any]:
    template = str(body.template_id) if body.template_id else None
    return documents.generate(who, str(case_id), body.kind, template, body.fields)


@router.get("/{case_id}/documents/{document_id}")
def download_document(case_id: UUID, document_id: UUID, who: Officer, documents: Documents) -> Response:
    filename, data = documents.read(who, str(case_id), str(document_id))
    return Response(
        data,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )
