"""Question -> tool and arguments. The model chooses; identifiers are read from the question by code."""

import json
import re
from typing import Any

from app.core.guard import tamil_share
from app.llm.client import Model, ModelError
from app.tools.registry import TOOLS

_PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?([6-9]\d{9})(?!\d)")
_IMEI = re.compile(r"(?<!\d)\d{15}(?!\d)")
_ACCOUNT = re.compile(r"(?<!\d)\d{11,14}(?!\d)")
_IP = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
_PORT = re.compile(r"(?:\bport|போர்ட்)\D{0,3}(\d{2,5})(?!\d)", re.I)
_DATE = re.compile(r"(?<!\d)(\d{4}-\d\d-\d\d)(?!\d)")
_CLOCK = re.compile(r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?!\d)")

PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "tool": {"type": "string", "enum": [*TOOLS, "none"]},
        "args": {"type": "object"},
    },
    "required": ["tool", "args"],
}


def language_of(question: str) -> str:
    return "ta" if tamil_share(question) >= 0.3 else "en"


def _system() -> str:
    tools = []
    for name, tool in TOOLS.items():
        fields = ", ".join(tool.args.model_fields)
        tools.append(f"- {name}({fields}): {tool.about}")
    return (
        "You choose which tool answers a police investigator's question about one case. The question may be"
        ' in English, Tamil, or Tamil written in English letters. Reply with JSON {"tool": ..., "args": ...}.'
        ' Use only the listed tools and argument names. Use tool "none" when no tool can answer it, such as'
        " an email address, an opinion, or something said in another case."
        " Dates are YYYY-MM-DD. For a month, give date_from and date_to. When the question refers to an"
        " earlier one ('that number', 'those', 'last month'), take the values from the previous plan.\n"
        "Tools:\n" + "\n".join(tools)
    )


def from_question(question: str, files: list[str]) -> dict[str, Any]:
    """Identifiers the officer typed. They override whatever the model wrote."""
    out: dict[str, Any] = {}
    if found := _IP.search(question):
        out["ip"] = found[0]
    if found := _PORT.search(question):
        out["port"] = int(found[1])
    if found := _IMEI.search(question):
        out["imei"] = found[0]
    rest = _IMEI.sub(" ", question)
    phones = _PHONE.findall(rest)
    if phones:
        out["numbers"] = phones
    if found := _ACCOUNT.search(_PHONE.sub(" ", rest)):
        out["account"] = found[0]
    if named := [
        f for f in files if f.lower() in question.lower() or f.rsplit("/", 1)[-1].lower() in question.lower()
    ]:
        out["file"] = max(named, key=len)
    dates = _DATE.findall(question)
    if dates:
        out["dates"] = sorted(dates)
    if found := _CLOCK.search(question):
        out["clock"] = f"{int(found[1]):02d}:{found[2]}"
    return out


def apply_identifiers(tool: str, args: dict[str, Any], found: dict[str, Any]) -> dict[str, Any]:
    fields = TOOLS[tool].args.model_fields
    out = {k: v for k, v in args.items() if k in fields and v not in (None, "")}
    for name in ("ip", "port", "imei", "account", "file"):
        if name in fields and name in found:
            out[name] = found[name]
    if "file" not in found:
        out.pop("file", None)  # a file name is only ever taken from the question, never made up
    numbers = found.get("numbers", [])
    if numbers:
        if "number" in fields:
            out["number"] = numbers[0]
        if "with_number" in fields and len(numbers) > 1:
            out["with_number"] = numbers[1]
    dates = found.get("dates", [])
    if dates and "date_from" in fields:
        out["date_from"] = dates[0]
        if "date_to" in fields:
            out["date_to"] = dates[-1]
    if "at" in fields and dates and "clock" in found:
        out["at"] = f"{dates[0]}T{found['clock']}:00"
    return out


def make_plan(
    model: Model, question: str, files: list[str], previous: dict[str, Any] | None
) -> dict[str, Any]:
    """{"tool", "args"}. File names stay out of the prompt: they are untrusted text."""
    user = question
    if previous:
        user = f"Previous plan: {json.dumps(previous, ensure_ascii=False)}\nQuestion: {question}"
    error = "no_reply"
    for _ in range(2):
        try:
            reply = json.loads(model.chat(_system(), user, PLAN_SCHEMA))
            tool = reply["tool"]
            if tool == "none":
                return {"tool": "none", "args": {}}
            if tool in TOOLS:
                args = reply.get("args") or {}
                return {"tool": tool, "args": apply_identifiers(tool, args, from_question(question, files))}
            error = "unknown_tool"
        except (ValueError, KeyError, TypeError) as e:
            error = type(e).__name__
    raise ModelError(error)
