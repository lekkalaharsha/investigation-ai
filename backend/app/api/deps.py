"""What the routes share: who is calling, and the services."""

from typing import Annotated

from fastapi import Depends, Request
from pydantic import BaseModel, ConfigDict

from app.api.security import RequireRole
from app.services.audit import AuditLog
from app.services.auth import AuthService, Principal
from app.services.cases import CaseService
from app.services.chat import ChatService
from app.services.documents import DocumentService
from app.services.imports import ImportService

Officer = Annotated[Principal, Depends(RequireRole("io"))]
Admin = Annotated[Principal, Depends(RequireRole("admin"))]
Anyone = Annotated[Principal, Depends(RequireRole("io", "admin"))]
AnyoneEvenLocked = Annotated[Principal, Depends(RequireRole("io", "admin", allow_locked=True, touch=False))]


def _auth(request: Request) -> AuthService:
    service: AuthService = request.app.state.auth
    return service


def _audit(request: Request) -> AuditLog:
    service: AuditLog = request.app.state.audit
    return service


def _cases(request: Request) -> CaseService:
    service: CaseService = request.app.state.cases
    return service


def _imports(request: Request) -> ImportService:
    service: ImportService = request.app.state.imports
    return service


def _chat(request: Request) -> ChatService:
    service: ChatService = request.app.state.chat
    return service


def _documents(request: Request) -> DocumentService:
    service: DocumentService = request.app.state.documents
    return service


Chat = Annotated[ChatService, Depends(_chat)]
Documents = Annotated[DocumentService, Depends(_documents)]
Auth = Annotated[AuthService, Depends(_auth)]
Audit = Annotated[AuditLog, Depends(_audit)]
Cases = Annotated[CaseService, Depends(_cases)]
Imports = Annotated[ImportService, Depends(_imports)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")
