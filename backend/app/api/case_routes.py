"""HTTP routes for cases and their evidence. Officers only: an admin can never reach case data (FR-1.3)."""

from datetime import date
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import Field

from app.api.deps import Body, Cases, Imports, Officer
from app.core.errors import AppError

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


# Built in later milestones. The role guard exists from day one.


@router.post("/{case_id}/chat")
def chat(case_id: str, who: Officer) -> None:
    raise AppError(501, "not_built_yet")


@router.post("/{case_id}/documents")
def generate_document(case_id: str, who: Officer) -> None:
    raise AppError(501, "not_built_yet")
