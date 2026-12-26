"""Builds the FastAPI application."""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import Engine
from starlette.exceptions import HTTPException

from app.api.case_routes import router as case_router
from app.api.routes import router
from app.api.security import LocalOnly
from app.core.errors import AppError
from app.llm.host import ModelHost
from app.logging_setup import get_logger
from app.services.audit import AuditLog
from app.services.auth import AuthService
from app.services.cases import CaseService
from app.services.chat import ChatService
from app.services.documents import DocumentService
from app.services.imports import ImportService

log = get_logger()


def create_app(
    *,
    auth: AuthService,
    audit: AuditLog,
    cases: CaseService,
    imports: ImportService,
    chat: ChatService,
    documents: DocumentService,
    engine: Engine,
    model_host: ModelHost | None = None,
    port: int,
    launch_token: str,
    ui_dir: Path | None = None,
) -> FastAPI:
    # The documentation pages load scripts from a CDN, so they stay off.
    app = FastAPI(title="InvestigationAI", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.auth = auth
    app.state.audit = audit
    app.state.cases = cases
    app.state.imports = imports
    app.state.chat = chat
    app.state.documents = documents
    app.state.engine = engine
    app.state.model_host = model_host

    @app.exception_handler(AppError)
    async def known_error(request: Request, e: AppError) -> JSONResponse:
        return JSONResponse({"error": e.code}, e.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, e: RequestValidationError) -> JSONResponse:
        # FastAPI's default answer repeats the input, which may be a password.
        return JSONResponse({"error": "invalid_request"}, 422)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, e: HTTPException) -> JSONResponse:
        return JSONResponse({"error": f"http_{e.status_code}"}, e.status_code)

    @app.exception_handler(Exception)
    async def unexpected(request: Request, e: Exception) -> JSONResponse:
        return JSONResponse({"error": "internal_error"}, 500)

    app.include_router(router)
    app.include_router(case_router)
    if ui_dir and ui_dir.is_dir():
        app.mount("/", StaticFiles(directory=ui_dir, html=True))
    app.add_middleware(LocalOnly, port=port, launch_token=launch_token)
    return app
