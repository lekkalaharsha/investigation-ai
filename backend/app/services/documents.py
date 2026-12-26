"""Reports, letters and email drafts from templates (FR-4.3, 4.4, 12).

Templates are untrusted files: placeholders are replaced as plain text, nothing in them is executed.
Email drafts are only ever files; the app has no way to send anything.
"""

import hashlib
import io
import os
import re
import zipfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import docx
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.oxml.parser import parse_xml
from docx.text.paragraph import Paragraph
from fpdf import FPDF
from fpdf.enums import WrapMode
from lxml import etree
from sqlalchemy import Connection, Engine, text

from app.core.config import AnalysisConfig
from app.core.errors import AppError
from app.core.guard import tamil_share
from app.llm import render
from app.services.audit import AuditLog
from app.services.auth import Principal
from app.services.cases import CaseService, as_officer
from app.tools.base import Context
from app.tools.registry import run_tool

DISCLAIMER = "This document is a processed extract. Original files are preserved unaltered."
KINDS = ("report", "letter", "email")
MAX_TEMPLATE = 2 * 1024 * 1024
_FIELD = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]{0,40})\s*\}\}")
_UNFILLED = re.compile(r"\{\{|\}\}|\{%|\[\[|\]\]|<[A-Za-z_ ]{2,30}>|_{3,}|\bTBD\b|\bXXXX+\b|\bTODO\b")
_REPORT_ONLY = {"source_files", "disclaimer"}
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")

BUILT_IN = {
    "report": [
        "Investigation report",
        "Case number: {{ case_number }}",
        "Police station: {{ police_station }}, {{ district }}",
        "Prepared by: {{ officer }} on {{ generated_at }}",
        "{{ findings }}",
    ],
    "letter": [
        "From: {{ officer_name_and_rank }}, {{ police_station }}, {{ district }}",
        "To: {{ addressee }}",
        "Date: {{ generated_at }}",
        "Subject: Request for records - case {{ case_number }}",
        "Sir/Madam,",
        "In connection with the above case, kindly furnish: {{ records_requested }}",
        "Period: {{ period }}",
        "Legal basis: {{ legal_basis }}",
        "Yours faithfully,",
        "{{ officer_name_and_rank }} (user {{ officer }})",
    ],
    "email": [
        "To: {{ addressee }}",
        "Subject: Request for records - case {{ case_number }}",
        "Sir/Madam,",
        "Kindly furnish: {{ records_requested }}",
        "Period: {{ period }}",
        "Regards,",
        "{{ officer_name_and_rank }}, {{ police_station }} (user {{ officer }}, {{ generated_at }})",
    ],
}


def _reaches_outside(rels: bytes) -> bool:
    """A linked template or picture would be fetched when the document is opened. A hyperlink only on a click."""
    return any(
        r.get("TargetMode") == "External" and not str(r.get("Type")).endswith("/hyperlink")
        for r in parse_xml(rels)  # python-docx's parser does not resolve entities
    )


def _zip_is_safe(data: bytes) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if (
                sum(i.file_size for i in z.infolist()) >= 20 * 1024 * 1024
                or "word/document.xml" not in z.namelist()
            ):
                return False
            return not any(_reaches_outside(z.read(n)) for n in z.namelist() if n.endswith(".rels"))
    except (zipfile.BadZipFile, etree.XMLSyntaxError):
        return False


def _paragraphs(document: Any) -> list[Any]:
    """Every paragraph, wherever Word put it: tables, content controls, text boxes, headers and footers."""
    roots = [document.element.body]
    for section in document.sections:
        for part in (section.header, section.footer, section.first_page_header, section.first_page_footer):
            if not part.is_linked_to_previous:
                roots.append(part._element)
    return [Paragraph(p, document._body) for root in roots for p in root.iter(qn("w:p"))]


def _nodes(paragraph: Any) -> list[Any]:
    """Text, line breaks and tabs of this paragraph, in reading order."""
    own = []
    for node in paragraph._p.iter(qn("w:t"), qn("w:br"), qn("w:cr"), qn("w:tab")):
        if node.getparent().tag != qn("w:r"):  # tab stop settings are also called w:tab
            continue
        parent = node.getparent()
        while parent.tag != qn("w:p"):
            parent = parent.getparent()
        if parent is paragraph._p:
            own.append(node)
    return own


def _line(paragraph: Any) -> str:
    marks = {qn("w:br"): "\n", qn("w:cr"): "\n", qn("w:tab"): "\t"}
    return "".join(n.text or "" if n.tag == qn("w:t") else marks[n.tag] for n in _nodes(paragraph))


def _write(first: Any, text_value: str) -> None:
    """Word shows a newline inside a text node as a space, so breaks and tabs become their own elements."""
    pieces = re.split(r"([\n\t])", text_value)
    first.text = pieces[0]
    first.set(qn("xml:space"), "preserve")
    last = first
    for piece in pieces[1:]:
        node = OxmlElement({"\n": "w:br", "\t": "w:tab"}.get(piece, "w:t"))
        if piece not in ("\n", "\t"):
            node.text = piece
            node.set(qn("xml:space"), "preserve")
        last.addnext(node)
        last = node


def _load(content: bytes | None, kind: str) -> Any:
    if content is None:
        document = docx.Document()
        for line in BUILT_IN[kind]:
            document.add_paragraph(line)
        return document
    if content.startswith(b"PK"):
        if not _zip_is_safe(content):
            raise AppError(422, "bad_template")
        try:
            return docx.Document(io.BytesIO(content))
        except Exception as e:  # python-docx raises many kinds of errors for damaged files
            raise AppError(422, "bad_template") from e
    try:
        lines = content.decode("utf-8-sig").splitlines()
    except UnicodeDecodeError as e:
        raise AppError(422, "bad_template") from e
    document = docx.Document()
    for line in lines:
        document.add_paragraph(line)
    return document


def fields_of(document: Any) -> list[str]:
    seen: list[str] = []
    for p in _paragraphs(document):
        seen += [f for f in _FIELD.findall(_line(p)) if f not in seen]
    return seen


def _fill(document: Any, values: dict[str, str]) -> None:
    for p in _paragraphs(document):
        whole = _line(p)
        if not _FIELD.search(whole):
            continue
        filled = _FIELD.sub(lambda m: values[m[1]], whole)
        # A placeholder may be split over several runs, so the paragraph is rewritten in its first run.
        nodes = _nodes(p)
        first = next(n for n in nodes if n.tag == qn("w:t"))
        for node in nodes:
            if node is first:
                continue
            if node.tag == qn("w:t"):
                node.text = ""
            else:
                node.getparent().remove(node)
        _write(first, filled)


def _text_of(document: Any) -> str:
    return "\n".join(_line(p) for p in _paragraphs(document))


def pdf_font() -> Path | None:
    """A font with Tamil letters. Windows ships Nirmala UI; it is used from there, not copied."""
    windows = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    for candidate in (windows / "Nirmala.ttc", windows / "Nirmala.ttf",
                      Path("/usr/share/fonts/truetype/noto/NotoSansTamil-Regular.ttf")):  # fmt: skip
        if candidate.is_file():
            return candidate
    return None


def to_pdf(body: str) -> bytes:
    font = pdf_font()
    if font is None:
        raise AppError(500, "pdf_font_missing")
    pdf = FPDF()
    pdf.set_auto_page_break(True, margin=18)
    pdf.add_page()
    pdf.add_font("body", fname=str(font))
    pdf.set_font("body", size=11)
    for line in body.split("\n"):
        # Tamil vowel signs are placed by shaping. Wrapped text guesses the script from the first letter, so a
        # line such as "Station: <Tamil>" has to be told that it contains Tamil.
        if tamil_share(line) > 0:
            pdf.set_text_shaping(True, script="taml", language="tam")
        else:
            pdf.set_text_shaping(True)
        pdf.multi_cell(
            0,
            6,
            line or " ",
            new_x="LMARGIN",
            new_y="NEXT",
            wrapmode=WrapMode.CHAR if len(line) > 90 and " " not in line else WrapMode.WORD,
        )
    return bytes(pdf.output())


class DocumentService:
    def __init__(
        self,
        engine: Engine,
        audit: AuditLog,
        cases: CaseService,
        rules: AnalysisConfig,
        output_root: Path,
        *,
        release: Callable[[], str | None] = lambda: None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._engine, self._audit, self._cases, self._rules = engine, audit, cases, rules
        self._root, self._release, self._clock = output_root, release, clock

    # -- templates ----------------------------------------------------------------------------------

    def save_template(self, who: Principal, name: str, kind: str, content: bytes) -> str:
        if kind not in KINDS or not name.strip():
            raise AppError(422, "bad_template")
        if len(content) > MAX_TEMPLATE:
            raise AppError(422, "template_too_large")
        fields = fields_of(_load(content, kind))
        if kind != "report" and _REPORT_ONLY & set(fields):
            raise AppError(422, "report_fields_in_letter")  # FR-4.3: no file names or hashes in letters
        with as_officer(self._engine, who.user_id) as c:
            template_id: str = c.execute(
                text(
                    "INSERT INTO templates (owner_id, name, kind, content) VALUES (CAST(:o AS uuid), :n, :k, :c)"
                    " ON CONFLICT (owner_id, name) DO UPDATE SET kind = :k, content = :c RETURNING id::text"
                ),
                {"o": who.user_id, "n": name.strip()[:100], "k": kind, "c": content},
            ).scalar_one()
            self._audit.append("template_saved", user_id=who.user_id, source_ref=template_id)
        return template_id

    def templates(self, who: Principal) -> list[dict[str, Any]]:
        with as_officer(self._engine, who.user_id) as c:
            rows = c.execute(
                text("SELECT id::text, name, kind, content FROM templates ORDER BY name")
            ).mappings()
            return [
                {
                    "id": r["id"],
                    "name": r["name"],
                    "kind": r["kind"],
                    "fields": fields_of(_load(bytes(r["content"]), r["kind"])),
                }
                for r in rows
            ]

    # -- documents ----------------------------------------------------------------------------------

    def listing(self, who: Principal, case_id: str) -> list[dict[str, Any]]:
        with as_officer(self._engine, who.user_id) as c:
            self._cases._get(c, case_id)
            rows = c.execute(
                text(
                    "SELECT id::text, name, kind, version, format, sha256, author, created_at FROM documents"
                    " WHERE case_id = CAST(:c AS uuid) ORDER BY created_at DESC, name, format"
                ),
                {"c": case_id},
            ).mappings()
            return [dict(r) for r in rows]

    def read(self, who: Principal, case_id: str, document_id: str) -> tuple[str, bytes]:
        with as_officer(self._engine, who.user_id) as c:
            row = c.execute(
                text(
                    "SELECT name, version, format, sha256 FROM documents"
                    " WHERE id = CAST(:d AS uuid) AND case_id = CAST(:c AS uuid)"
                ),
                {"d": document_id, "c": case_id},
            ).first()
        if row is None:
            raise AppError(404, "document_not_found")
        filename = f"{row.name}_v{row.version}.{row.format}"
        try:
            data = (self._root / case_id / filename).read_bytes()
        except OSError as e:
            raise AppError(404, "document_not_found") from e
        if hashlib.sha256(data).hexdigest() != row.sha256:
            raise AppError(409, "document_changed")
        return filename, data

    def generate(
        self, who: Principal, case_id: str, kind: str, template_id: str | None, given: dict[str, str]
    ) -> dict[str, Any]:
        """Fills a template. Returns {"missing": [...]} and writes nothing while a field has no value."""
        if kind not in KINDS:
            raise AppError(422, "bad_template")
        with as_officer(self._engine, who.user_id) as c:
            case = self._cases._get(c, case_id)
            content = None
            name = kind
            if template_id:
                row = c.execute(
                    text("SELECT name, content FROM templates WHERE id = CAST(:t AS uuid) AND kind = :k"),
                    {"t": template_id, "k": kind},
                ).first()
                if row is None:
                    raise AppError(404, "template_not_found")
                content, name = bytes(row.content), row.name
            document = _load(content, kind)
            template_text = _FIELD.sub(" ", _text_of(document))
            values = self._values(c, who, case, kind)
        for key, value in given.items():
            value = _CONTROL.sub("", value).strip()[:4000]
            if key not in values and value:
                values[key] = value
        missing = [f for f in fields_of(document) if not values.get(f)]
        if missing:
            return {"missing": missing}
        _fill(document, values)
        if kind == "report":
            self._add_required_parts(document, values)
        body = _text_of(document)
        # The template and what the officer typed are checked, not evidence: a file may be called cdr___1.csv.
        if any(_UNFILLED.search(t) for t in (template_text, *(_CONTROL.sub("", v) for v in given.values()))):
            raise AppError(422, "unfilled_placeholder")
        if kind != "report" and ("processed extract" in body.lower() or re.search(r"\b[0-9a-f]{64}\b", body)):
            raise AppError(422, "report_fields_in_letter")
        return {"missing": [], "documents": self._save(who, case_id, kind, name, document, body)}

    def _add_required_parts(self, document: Any, values: dict[str, str]) -> None:
        """FR-4.3: a report has these even when the officer's template left them out."""
        body = _text_of(document)
        for needed, line in (
            (values["case_number"], f"Case number: {values['case_number']}"),
            (values["officer"], f"Prepared by: {values['officer']}"),
            (values["generated_at"], f"Generated: {values['generated_at']}"),
            (values["source_files"], "Source files (name and SHA-256):\n" + values["source_files"]),
            (DISCLAIMER, DISCLAIMER),
        ):
            if not re.search(
                rf"(?<!\w){re.escape(line if needed == values['officer'] else needed)}(?!\w)", body
            ):
                for part in line.split("\n"):
                    document.add_paragraph(part)

    def _values(self, c: Connection, who: Principal, case: dict[str, Any], kind: str) -> dict[str, str]:
        case_id = str(case["id"])
        now = self._clock().astimezone(ZoneInfo(self._rules.display_tz))
        username = c.execute(
            text("SELECT username FROM users WHERE id = CAST(:u AS uuid)"), {"u": who.user_id}
        ).scalar()
        values = {
            "case_number": case["crime_no"],
            "police_station": case["station"],
            "district": case["district"],
            "incident_date": case["incident_date"].isoformat(),
            "officer": str(username),
            "generated_at": now.strftime("%Y-%m-%d %H:%M"),
        }
        if kind != "report":
            return values
        sources = c.execute(
            text(
                "SELECT rel_path, sha256 FROM files WHERE case_id = CAST(:c AS uuid) AND status = 'parsed'"
                " ORDER BY rel_path"
            ),
            {"c": case_id},
        ).all()
        if not sources:
            raise AppError(409, "nothing_imported")
        ctx = Context(c, case_id, who.user_id, self._rules)
        parts = []
        for tool in ("case_summary", "rapid_transfers", "next_steps"):
            result = run_tool(ctx, tool, {})
            if result.values:
                parts.append(render.render(tool, result.values, "en", pattern=tool != "case_summary"))
        return values | {
            "findings": "\n\n".join(parts),
            "source_files": "\n".join(f"{s.rel_path}  {s.sha256}" for s in sources),
            "disclaimer": DISCLAIMER,
        }

    def _save(
        self, who: Principal, case_id: str, kind: str, name: str, document: Any, body: str
    ) -> list[dict[str, Any]]:
        safe = re.sub(r"[^\w\- ]", "_", name).strip()[:60] or kind
        if kind == "email":
            outputs = [("txt", body.encode("utf-8"))]
        else:
            buffer = io.BytesIO()
            document.save(buffer)
            outputs = [("docx", buffer.getvalue()), ("pdf", to_pdf(body))]
        folder = self._root / case_id
        folder.mkdir(parents=True, exist_ok=True)
        made = []
        with as_officer(self._engine, who.user_id) as c:
            c.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
                {"k": f"doc {case_id} {safe.lower()}"},
            )
            version = c.execute(
                text(
                    "SELECT coalesce(max(version), 0) + 1 FROM documents WHERE case_id = CAST(:c AS uuid) AND lower(name) = lower(:n)"
                ),
                {"c": case_id, "n": safe},
            ).scalar_one()
            username = c.execute(
                text("SELECT username FROM users WHERE id = CAST(:u AS uuid)"), {"u": who.user_id}
            ).scalar()
            # Windows file names ignore case, and a failed save may have left a file behind.
            while any((folder / f"{safe}_v{version}.{extension}").exists() for extension, _ in outputs):
                version += 1
            for extension, data in outputs:
                with open(folder / f"{safe}_v{version}.{extension}", "xb") as f:  # never overwrites
                    f.write(data)
                row = {
                    "c": case_id, "n": safe, "k": kind, "v": version, "f": extension,
                    "s": hashlib.sha256(data).hexdigest(), "a": username, "t": self._clock(),
                }  # fmt: skip
                document_id = c.execute(
                    text(
                        "INSERT INTO documents (case_id, name, kind, version, format, sha256, author, created_at)"
                        " VALUES (CAST(:c AS uuid), :n, :k, :v, :f, :s, :a, :t) RETURNING id::text"
                    ),
                    row,
                ).scalar_one()
                self._audit.append(
                    "document_generated", user_id=who.user_id, case_id=case_id, source_ref=document_id,
                    payload={"kind": kind, "version": version}, model_release_id=self._release(),
                )  # fmt: skip
                made.append({"id": document_id, "name": safe, "version": version, "format": extension})
        return made
