"""Citation guard (04_ANSWER_POLICY.md section 3): a draft answer is checked by code before it is shown.

It checks numbers, dates, addresses and amounts against what the tool returned, and the wording rules.
It cannot check names or whether a sentence draws the right conclusion from correct numbers.
"""

import re
from collections.abc import Iterable
from datetime import date, datetime
from decimal import Decimal
from typing import Any

_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
_PHONE_SPACED = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?([6-9]\d{4})[\s-](\d{5})(?!\d)")
_DIGITS = re.compile(r"(?<!\d)\d{9,22}(?!\d)")
_IP = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
_D_YMD = re.compile(r"(?<!\d)(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?!\d)")
_D_DMY = re.compile(r"(?<!\d)(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})(?!\d)")
_D_DMON = re.compile(r"(?<!\d)(\d{1,2})[-\s]([A-Za-z]{3})[A-Za-z]*[-\s,]+(\d{4})(?!\d)")
_TIME = re.compile(r"(?<!\d)\d{1,2}:\d{2}(?::\d{2})?(?!\d)")
_NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
_CURRENCY = re.compile(r"(?:\brs\.?|\binr|₹)\s*(?=\d)", re.I)
_SCALE = {"thousand": 1e3, "lakh": 1e5, "lakhs": 1e5, "crore": 1e7, "crores": 1e7, "million": 1e6}
_SCALED = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*(thousand|lakhs?|crores?|million)\b", re.I)
# Amounts and counts written as words cannot be checked against the data, so a draft may not use them.
_WORDED = re.compile(
    r"\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen"
    r"|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|lakhs?|crores?"
    r"|million)\b|ஆயிரம்|லட்சம்|கோடி",
    re.I,
)

_LEGAL = re.compile(
    r"\b(?:section|sec\.|u/s)\s*\d+|\b(?:BNS|BNSS|IPC|BSA|PMLA|CrPC)\b|\bIT Act\b|Information Technology Act|பிரிவு\s*\d+",
    re.I,
)
_VERDICT = re.compile(
    r"\b(?:is|are|was|were)\s+(?:the\s+|a\s+)?(?:guilty|culprit|criminal|fraudster|scammer)\b"
    r"|\bproves?\s+(?:that\s+)?(?:he|she|they|the suspect|guilt)\b|\b(?:definitely|clearly)\s+(?:guilty|involved|committed)\b"
    r"|\bconfirmed\s+(?:fraud|guilt|crime)\b|\bcommitted\s+the\s+(?:crime|fraud|offence)\b"
    r"|குற்றவாளி|kutravaali|kuttravali",
    re.I,
)
INDICATOR_WORDS = re.compile(r"indicator|குறிகாட்டி", re.I)


def tamil_share(text: str) -> float:
    letters = [c for c in text if c.isalpha() or "\u0b80" <= c <= "\u0bff"]
    return sum("\u0b80" <= c <= "\u0bff" for c in letters) / len(letters) if letters else 0.0


def _day(y: str, m: int | str, d: str) -> str | None:
    try:
        return date(int(y), int(m), int(d)).isoformat()
    except ValueError:
        return None


def join_phone(text: str) -> str:
    return _PHONE_SPACED.sub(lambda m: m.group(1) + m.group(2), text)


def _canon(run: str) -> str:
    return run[2:] if len(run) == 12 and run.startswith("91") and run[2] in "6789" else run


def entities(text: str) -> set[str]:
    """Every checkable thing named in a text, in one canonical form."""
    text = _CURRENCY.sub(" ", join_phone(text))
    out = {f"ip {m}" for m in _IP.findall(text)}
    for figure, scale in _SCALED.findall(text):
        out.add(f"number {float(figure.replace(',', '')) * _SCALE[scale.lower()]:.2f}")
    text = _SCALED.sub(" ", text)
    dates: list[str | None] = [_day(y, m, d) for y, m, d in _D_YMD.findall(text)]
    dates += [_day(y, m, d) for d, m, y in _D_DMY.findall(text)]
    dates += [
        _day(y, _MONTHS.index(m.lower()) + 1, d) for d, m, y in _D_DMON.findall(text) if m.lower() in _MONTHS
    ]
    out |= {f"date {d}" for d in dates if d}
    if None in dates:
        out.add("date that does not exist")
    for pattern in (_IP, _D_YMD, _D_DMY, _D_DMON):
        text = pattern.sub(" ", text)
    out |= {f"time {int(t.split(':')[0]):02d}:{t.split(':')[1]}" for t in _TIME.findall(text)}
    text = _TIME.sub(" ", text)
    out |= {f"id {_canon(r)}" for r in _DIGITS.findall(text)}
    text = _DIGITS.sub(" ", text)
    for token in _NUMBER.findall(text):
        number = token.rstrip(",").replace(",", "")
        out.add(f"number {float(number):.2f}")
    return out


def facts(value: Any) -> Iterable[str]:
    """The same canonical forms for everything inside a tool result."""
    if isinstance(value, dict):
        for v in value.values():
            yield from facts(v)
    elif isinstance(value, list | tuple):
        for v in value:
            yield from facts(v)
    elif isinstance(value, bool) or value is None:
        return
    elif isinstance(value, datetime):
        yield f"date {value.date().isoformat()}"
        yield f"time {value.hour:02d}:{value.minute:02d}"
    elif isinstance(value, date):
        yield f"date {value.isoformat()}"
    elif isinstance(value, int | float | Decimal):
        yield f"number {float(value):.2f}"
        if isinstance(value, int) and len(str(value)) >= 9:
            yield f"id {_canon(str(value))}"
    else:
        yield from entities(str(value))


def violations(
    draft: str, question: str, known: Any, *, language: str, pattern: bool = False, legal: bool = False
) -> list[str]:
    """Why a draft may not be shown. An empty list means it passed."""
    out = []
    unknown = entities(draft) - set(facts(known)) - entities(question)
    if unknown:
        out.append("not_in_data: " + ", ".join(sorted(unknown)[:5]))
    allowed = f"{question} {known}".lower()
    if any(w.lower() not in allowed for w in _WORDED.findall(_SCALED.sub(" ", draft))):
        out.append("number_in_words")
    if _VERDICT.search(draft):
        out.append("verdict_wording")
    if not legal and _LEGAL.search(draft):
        out.append("unasked_legal_provision")
    if legal and not (("advisory" in draft.lower() or "ஆலோசனை" in draft) and "Legal Cell" in draft):
        out.append("legal_without_advisory_note")
    if pattern and not INDICATOR_WORDS.search(draft):
        out.append("pattern_not_called_indicator")
    share = tamil_share(draft)
    if (language == "ta" and share < 0.3) or (language != "ta" and share > 0.05):
        out.append("wrong_language")
    return out
