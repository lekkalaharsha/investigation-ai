"""The case conversation (FR-7, 11): every question and answer is kept with its case and audited."""

import json
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Connection, Engine, text

from app.core.config import AnalysisConfig
from app.core.errors import AppError
from app.llm.client import Model, ModelError
from app.llm.intent import document_request
from app.llm.pipeline import Answer, answer
from app.llm.plan import language_of, shown
from app.services.audit import AuditLog
from app.services.auth import Principal
from app.services.cases import CaseService, as_officer
from app.tools.base import Context

MAX_QUESTION = 2000
ModelSource = Callable[[], tuple[Model | None, str | None]]


def _no_model() -> tuple[Model | None, str | None]:
    return None, None


class ChatService:
    def __init__(
        self,
        engine: Engine,
        audit: AuditLog,
        cases: CaseService,
        rules: AnalysisConfig,
        *,
        model: ModelSource = _no_model,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._engine, self._audit, self._cases, self._rules = engine, audit, cases, rules
        self.model, self._clock = model, clock
        self.engine = engine

    def history(self, who: Principal, case_id: str) -> list[dict[str, Any]]:
        with as_officer(self._engine, who.user_id) as c:
            self._cases._get(c, case_id)
            rows = c.execute(
                text(
                    "SELECT id, role, body, meta, created_at FROM chat_messages"
                    " WHERE case_id = CAST(:c AS uuid) ORDER BY id"
                ),
                {"c": case_id},
            ).mappings()
            return [dict(r) for r in rows]

    def ask(
        self,
        who: Principal,
        case_id: str,
        question: str,
        *,
        plan: dict[str, Any] | None = None,
        language: str | None = None,
    ) -> dict[str, Any]:
        question = question.strip().replace("\x00", "")
        if not question and plan is None:
            raise AppError(422, "empty_question")
        if len(question) > MAX_QUESTION:
            raise AppError(422, "question_too_long")
        model, release = self.model()
        if plan is None and (wanted := document_request(question)):
            return self._offer_document(who, case_id, question, language, wanted)
        if plan is None and model is None:
            raise AppError(409, "model_unavailable")
        with as_officer(self._engine, who.user_id) as c:
            self._cases._get(c, case_id)  # 404 before anything is read
        with as_officer(self._engine, who.user_id) as c:
            c.execute(text("SET TRANSACTION READ ONLY"))
            try:
                got = answer(
                    Context(c, case_id, who.user_id, self._rules),
                    question,
                    model=model,
                    files=self._file_names(c, case_id),
                    previous=self._previous(c, case_id),
                    plan=plan,
                    language=language,
                )
            except ModelError as e:
                raise AppError(503, "model_failed") from e
            meta = self._meta(c, got, release)
        asked = question or f"[{got.tool}]"
        with as_officer(self._engine, who.user_id) as c:
            self._store(c, case_id, "officer", asked, {})
            self._store(c, case_id, "assistant", got.text, meta)
            self._audit.append(
                "chat_answered",
                user_id=who.user_id,
                case_id=case_id,
                payload={
                    "tool": got.tool or "none",
                    "refused": got.refused,
                    "by_model": got.written_by == "model",
                    "drafts_rejected": len(got.guard_failures),
                    "sources": got.source_total,
                },
                model_release_id=release,
            )
        return {"role": "assistant", "body": got.text, "meta": meta}

    def _offer_document(
        self, who: Principal, case_id: str, question: str, language: str | None, wanted: dict[str, str]
    ) -> dict[str, Any]:
        """FR-12.1: point the officer to the form. Nothing is written until they confirm it there."""
        tamil = (language or language_of(question)) == "ta"
        said = (
            "கீழே உள்ள ஆவணப் படிவத்தைச் சரிபார்த்து 'ஆவணத்தை உருவாக்கு' என்பதை அழுத்தவும்."
            if tamil
            else "Check the form under Documents below and press Create document."
        )
        meta: dict[str, Any] = {"document": wanted, "refused": False, "sources": [], "source_total": 0}
        with as_officer(self._engine, who.user_id) as c:
            self._cases._get(c, case_id)
            self._store(c, case_id, "officer", question, {})
            self._store(c, case_id, "assistant", said, meta)
            self._audit.append(
                "chat_answered", user_id=who.user_id, case_id=case_id, payload={"tool": "make_document"}
            )
        return {"role": "assistant", "body": said, "meta": meta}

    def _meta(self, c: Connection, got: Answer, release: str | None) -> dict[str, Any]:
        numbers: dict[str, str] = dict(c.execute(text("SELECT id::text, crime_no FROM cases")).tuples().all())
        sources = [asdict(r) | {"case": numbers.get(r.case_id, "")} for r in got.sources]
        meta = {
            "tool": got.tool,
            "args": got.args,
            "params": got.params,
            "refused": got.refused,
            "written_by": got.written_by,
            "language": got.language,
            "model": release,
            "sources": sources,
            "source_total": got.source_total,
        }
        out: dict[str, Any] = json.loads(json.dumps(meta, default=str))
        return out

    def _file_names(self, c: Connection, case_id: str) -> list[str]:
        found = c.execute(text("SELECT rel_path FROM files WHERE case_id = CAST(:c AS uuid)"), {"c": case_id})
        return list(found.scalars())

    def _previous(self, c: Connection, case_id: str) -> dict[str, Any] | None:
        """The last analysis of this case only: nothing carries over from another case (FR-11.3)."""
        found = c.execute(
            text(
                "SELECT meta, body FROM chat_messages WHERE case_id = CAST(:c AS uuid) AND role = 'assistant'"
                " AND meta->>'tool' IS NOT NULL ORDER BY id DESC LIMIT 1"
            ),
            {"c": case_id},
        ).first()
        if found is None:
            return None
        return {"tool": found.meta["tool"], "args": found.meta["args"], "shown": shown(found.body)}

    def _store(self, c: Connection, case_id: str, role: str, body: str, meta: dict[str, Any]) -> None:
        c.execute(
            text(
                "INSERT INTO chat_messages (case_id, role, body, meta, created_at)"
                " VALUES (CAST(:c AS uuid), :r, :b, CAST(:m AS jsonb), :n)"
            ),
            {"c": case_id, "r": role, "b": body, "m": json.dumps(meta), "n": self._clock()},
        )
