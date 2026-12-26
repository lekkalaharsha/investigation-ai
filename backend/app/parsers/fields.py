"""Column names used by operators and banks, and how to read the values in them (FR-5)."""

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

from app.core.record_type import split_camel

# field -> the header texts it may appear under, after `header_key`
_ALIASES: dict[str, dict[str, str]] = {
    "cdr": {
        "a_party": r"(calling|a) (party|number|no)( number| no)?|caller( no| number)?|target( no| number)?|msisdn|search value",
        "b_party": r"(called|other|b) (party|number|no)( number| no)?|diall?ed (number|no)|connected number",
        "date": r"(call )?date",
        "time": r"(call )?time|call start time|start time",
        "datetime": r"(call )?date( and)? time|(call )?start date time|call date and time",
        "duration": r"(dur|duration|call duration)( in)?( s| sec| secs| seconds)?",
        "call_type": r"call type|type|call direction|direction|service type",
        "imei": r"imei( no| number)?( a)?",
        "imsi": r"imsi( no| number)?( a)?",
        "cell_id": r"cell( global)? id|first( cell global id| cgi| cell id)|cgi|cell",
        "tower": r"tower( location| name)?|location|site( name| address| location)?|first cell address",
    },
    "ipdr": {
        "subscriber_id": r"subscriber( id)?|msisdn|mobile( no| number)?|user id",
        "private_ip": r"(private|source|src|internal) ip( address)?",
        "private_port": r"(private|source|src|internal) port( no)?",
        "public_ip": r"(public|nat|natted|translated) ip( address)?",
        "public_port": r"(public|nat|natted|translated) port( no)?",
        "dest_ip": r"(destination|dest|dst|remote|server) ip( address)?",
        "dest_port": r"(destination|dest|dst|remote|server) port( no)?",
        "start": r"(session )?start( date)?( time)?",
        "end": r"(session )?end( date)?( time)?",
        "bytes_up": r"bytes up(loaded)?|uplink( bytes| volume| data)?|data up(link)?( volume)?",
        "bytes_down": r"bytes down(loaded)?|downlink( bytes| volume| data)?|data down(link)?( volume)?",
    },
    "caf": {
        "msisdn": r"mobile( no| number)?|msisdn|phone( no| number)?|telephone( no| number)?",
        "name": r"(subscriber|customer|applicant|holder)( s)? name|name of( the)? (subscriber|customer|applicant)|name",
        "father_spouse": r"(father|husband|guardian)( s)?( name| spouse name)?|spouse( name)?|father spouse( name)?",
        "dob": r"dob|date of birth",
        "address": r"(local |permanent |residential )?address",
        "id_type": r"(id|poi)( proof)? type|id proof",
        "id_number": r"(id|poi)( proof)? (number|no)|aadhaa?r( no| number)?",
        "iccid": r"iccid|sim( card)?( no| number| serial no)?",
        "imei_activation": r"imei( at activation| no| number)?",
        "activation_date": r"activation date|date of activation",
        "operator": r"operator|service provider|tsp",
        "circle": r"circle|service area|lsa",
    },
    "bank": {
        "date": r"(txn|transaction|tran|trans|post|posting) ?date|date",
        "value_date": r"value date|value dt",
        "narration": r"description|narration|particulars|remarks|(transaction )?(details|remarks|description)",
        "reference": r"(ref|reference)( no| number)?|(chq|cheque)( ref)?( no| number)?|utr( no| number)?|chq ref number",
        "debit": r"(debit|withdrawals?|dr)( amount| amt)?",
        "credit": r"(credit|deposits?|cr)( amount| amt)?",
        "amount": r"(txn |transaction )?amount|amt",
        "dr_cr": r"dr cr|cr dr|debit credit",
        "balance": r"((closing|running|available) )?bal(ance)?( amount)?",
        "mode": r"mode|channel|(txn|transaction) (mode|type)",
    },
}  # fmt: skip
_COMPILED = {
    kind: {name: re.compile(pattern) for name, pattern in fields.items()} for kind, fields in _ALIASES.items()
}
FIELDS = {kind: list(fields) for kind, fields in _ALIASES.items()}
# every group needs at least one of its fields
REQUIRED: dict[str, list[tuple[str, ...]]] = {
    "cdr": [("a_party",), ("b_party",), ("date", "datetime")],
    "ipdr": [("start",), ("private_ip", "public_ip")],
    "caf": [("msisdn",), ("name",)],
    "bank": [("date", "value_date"), ("debit", "credit", "amount")],
}

_NOT_WORD = re.compile(r"[^a-z0-9]+")


def header_key(cell: str) -> str:
    """'Duration(s)' -> 'duration s', 'Withdrawal (INR)' -> 'withdrawal'."""
    key = _NOT_WORD.sub(" ", split_camel(cell).lower().replace("&", " and ")).strip()
    return re.sub(r"( in)? (inr|rs|rupees)$", "", key)


def column_map(record_type: str, header: list[str]) -> dict[str, int]:
    found: dict[str, int] = {}
    keys = [header_key(cell) for cell in header]
    for name, pattern in _COMPILED[record_type].items():
        for index, key in enumerate(keys):
            if index not in found.values() and pattern.fullmatch(key):
                found[name] = index
                break
    return found


def is_complete(record_type: str, mapping: dict[str, int]) -> bool:
    return all(any(name in mapping for name in group) for group in REQUIRED[record_type])


class BadValue(ValueError):  # noqa: N818 - raised for one cell, caught per row
    """The reason is a fixed name shown to the officer."""


_MONTHS = {
    m: i
    for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1
    )
}
_WHEN = re.compile(
    r"(\d{1,4})[-/. ](\d{1,2}|[A-Za-z]{3,9})[-/. ,]+(\d{2,4})"
    r"(?:[ T,]+(\d{1,2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?\s*([AaPp])?\.?[Mm]?\.?)?"
)


def when(date: str, time: str = "") -> datetime:
    """Indian records write day before month. A four-digit first part means year first."""
    text = f"{date.strip()} {time.strip()}".strip()
    if time and date.endswith("00:00:00"):  # a date cell from Excel with the time in its own column
        text = f"{date[:-9]} {time.strip()}"
    m = _WHEN.fullmatch(text)
    if not m:
        raise BadValue("bad_date")
    first, month_text, last, hour, minute, second, half = m.groups()
    month = int(month_text) if month_text.isdigit() else _MONTHS.get(month_text[:3].lower(), 0)
    if len(first) == 4:
        year, day = int(first), int(last)
    else:
        day, year = int(first), int(last) + (2000 if len(last) == 2 else 0)
    h = int(hour or 0)
    if half:
        h = h % 12 + (12 if half.lower() == "p" else 0)
    try:
        return datetime(year, month, day, h, int(minute or 0), int(second or 0))
    except ValueError as e:
        raise BadValue("bad_date") from e


_DIGITS = re.compile(r"[0-9]{1,18}")  # str.isdigit() also accepts characters int() cannot read


def seconds(value: str) -> int | None:
    value = value.strip()
    if not value or value == "-":
        return None
    parts = value.split(":")
    if len(parts) <= 3 and all(_DIGITS.fullmatch(p) for p in parts):
        total = 0
        for p in parts:
            total = total * 60 + int(p)
        if total < 7 * 86400:
            return total
    raise BadValue("bad_duration")


_CURRENCY = re.compile(r"(?i)rs\.?|inr|₹|cr\.?|dr\.?|[,\s]")


def amount(value: str) -> str | None:
    text = _CURRENCY.sub("", value.strip())
    if not text or text == "-":
        return None
    if text.startswith("(") and text.endswith(")"):
        text = "-" + text[1:-1]
    try:
        number = Decimal(text)
    except InvalidOperation as e:
        raise BadValue("bad_amount") from e
    if not number.is_finite() or abs(number) >= Decimal("1e15"):
        raise BadValue("bad_amount")
    return f"{number:.2f}"


def whole(value: str, reason: str, limit: int = 2**62) -> int | None:
    text = value.strip()
    if not text or text == "-":
        return None
    if not _DIGITS.fullmatch(text) or int(text) > limit:
        raise BadValue(reason)
    return int(text)


_INDIAN_MOBILE = re.compile(r"(?:\+?91|0)?([6-9]\d{9})")


def phone(value: str) -> str:
    """+91, 91 and 0 prefixes are removed so one number is one number. Sender names are kept."""
    text = re.sub(r"[\s\-()]", "", value)
    m = _INDIAN_MOBILE.fullmatch(text)
    return m.group(1) if m else value.strip()


_ROUNDED = re.compile(r"\d(\.\d+)?E\+\d+", re.I)


def lost_precision(value: str) -> bool:
    """Excel shows long numbers like 9.9E+14 and saves them that way: digits are gone."""
    return bool(_ROUNDED.fullmatch(value.strip()))
