"""Shared, stdlib-only entity extraction used by BOTH the case generator and the QA scorer.

Keeping one implementation guarantees the "universe of allowed values" built at generation time and the
"entities found in an answer" built at scoring time use identical rules.

Entity classes (all canonicalised):
  digits  - digit runs of 9..22 chars: phones (10-digit, +91/91 prefix stripped), IMEI(15), accounts, UPI refs, ICCID
  ips     - dotted IPv4
  dates   - ISO yyyy-mm-dd (accepts yyyy-mm-dd, dd-mm-yyyy, dd/mm/yyyy, yyyy/mm/dd, dd-Mon-yyyy, dd Mon yyyy)
  amounts - ONLY currency-marked amounts in answers (Rs / INR / ₹); universe holds txn amounts + balances
"""
from __future__ import annotations

import re
from datetime import date

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}

_PHONE_SPACED = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?([6-9]\d{4})[\s-](\d{5})(?!\d)")
_DIGITS = re.compile(r"(?<!\d)\d{9,22}(?!\d)")
_IP = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
_D_YMD = re.compile(r"(?<!\d)(\d{4})[-/](\d{2})[-/](\d{2})(?!\d)")
_D_DMY = re.compile(r"(?<!\d)(\d{1,2})[-/](\d{1,2})[-/](\d{4})(?!\d)")
_D_DMON = re.compile(r"(?<!\d)(\d{1,2})[-\s]([A-Za-z]{3})[A-Za-z]*[-\s,]+(\d{4})(?!\d)")
_TIME = re.compile(r"(?<!\d)\d{1,2}:\d{2}(?::\d{2})?(?!\d)")
_AMOUNT = re.compile(r"(?:Rs\.?|INR|₹)\s*([\d,]+(?:\.\d{1,2})?)", re.I)
_NUM = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")


def canon_digits(run: str) -> str:
    if len(run) == 12 and run.startswith("91") and run[2] in "6789":
        return run[2:]
    return run


def _mk(y: int, m: int, d: int) -> str | None:
    try:
        return date(y, m, d).isoformat()
    except ValueError:
        return None


def extract_dates(text: str) -> set[str]:
    out: set[str] = set()
    for y, m, d in _D_YMD.findall(text):
        v = _mk(int(y), int(m), int(d))
        if v:
            out.add(v)
    for d, m, y in _D_DMY.findall(text):
        v = _mk(int(y), int(m), int(d))
        if v:
            out.add(v)
    for d, mon, y in _D_DMON.findall(text):
        mi = MONTHS.get(mon.lower())
        if mi:
            v = _mk(int(y), mi, int(d))
            if v:
                out.add(v)
    return out


def extract_ips(text: str) -> set[str]:
    return {m for m in _IP.findall(text) if all(int(p) <= 255 for p in m.split("."))}


def extract_digits(text: str) -> set[str]:
    text = _PHONE_SPACED.sub(lambda m: m.group(1) + m.group(2), text)
    return {canon_digits(r) for r in _DIGITS.findall(text)}


def extract_amounts_marked(text: str) -> set[float]:
    out = set()
    for a in _AMOUNT.findall(text):
        try:
            out.add(round(float(a.replace(",", "").rstrip(".")), 2))
        except ValueError:
            pass
    return out


def strip_structured(text: str) -> str:
    """Remove dates, times, IPs and long digit runs so remaining numbers are plain counts/amounts."""
    t = _PHONE_SPACED.sub(lambda m: m.group(1) + m.group(2), text)
    t = _D_YMD.sub(" ", t)
    t = _D_DMY.sub(" ", t)
    t = _D_DMON.sub(" ", t)
    t = _TIME.sub(" ", t)
    t = _IP.sub(" ", t)
    t = _DIGITS.sub(" ", t)
    return t


def numeric_tokens(text: str) -> set[float]:
    out = set()
    for tok in _NUM.findall(strip_structured(text)):
        tok = tok.rstrip(",").replace(",", "")
        try:
            out.add(round(float(tok), 2))
        except ValueError:
            pass
    return out


def entities(text: str) -> dict[str, set]:
    return {"digits": extract_digits(text), "ips": extract_ips(text), "dates": extract_dates(text)}


def tamil_ratio(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 0.0
    return sum("஀" <= c <= "௿" for c in letters) / len(letters)


def norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())
