"""Reads one confirmed file into records. Every record keeps its row or page, and every row that
cannot be used is returned with a reason: nothing is dropped without saying so (FR-5.5, 5.6).

This module only reads the file it is given. It has no database and no network.
"""

import hashlib
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import IO, Any

from app.parsers import read
from app.parsers.fields import (
    BadValue,
    amount,
    column_map,
    header_key,
    is_complete,
    lost_precision,
    phone,
    seconds,
    when,
    whole,
)

Record = dict[str, Any]


@dataclass
class Parsed:
    records: list[Record] = field(default_factory=list)
    rejected: list[Record] = field(default_factory=list)  # row_no, page_no, reason, raw
    warnings: Counter[str] = field(default_factory=Counter)
    rows_read: int = 0
    header: list[str] | None = None
    sample: list[list[str]] = field(default_factory=list)  # first rows, to choose columns from
    error: str | None = None  # a fixed name: the file could not be used at all
    sha256: str = ""

    def reject(self, row_no: int, reason: str, raw: str, page_no: int | None = None) -> None:
        self.rejected.append({"row_no": row_no, "page_no": page_no, "reason": reason, "raw": raw})

    def add(self, row_no: int, raw: str, values: Record, page_no: int | None = None) -> None:
        self.records.append({"row_no": row_no, "page_no": page_no, "raw": raw} | values)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self) | {"warnings": dict(self.warnings)}


Layout = tuple[list[str], dict[str, int]]  # header keys, column choice


def parse_file(
    path: Path, record_type: str, mapping: dict[str, int] | None = None, *, saved: Sequence[Layout] = ()
) -> Parsed:
    """`mapping` is the column choice the officer confirmed for a layout this app does not know."""
    result = Parsed()
    with open(path, "rb") as f:
        digest = hashlib.sha256()
        while chunk := f.read(1024 * 1024):
            digest.update(chunk)
        result.sha256 = digest.hexdigest()  # of what is about to be read, to compare with the first read
        try:
            _parse(f, record_type, mapping, saved, result)
        except read.ReadError as e:
            result.error = str(e)
    return result


def _parse(
    f: IO[bytes], record_type: str, mapping: dict[str, int] | None, saved: Sequence[Layout], out: Parsed
) -> None:
    f.seek(0)
    head = f.read(1024)
    if not head:
        raise read.ReadError("empty_file")
    if b"%PDF-" in head:
        pages = read.pdf_pages(f)
        if record_type == "bank":
            _statement_pages(pages, out)
        elif record_type == "caf":
            _form_pages(pages, out)
        else:
            _plain([(n, line) for n, page in enumerate(pages, 1) for line in page], out)
    elif record_type not in ("cdr", "ipdr", "caf", "bank"):
        is_table = head.startswith((b"PK\x03\x04", b"\xd0\xcf\x11\xe0"))
        rows = [" | ".join(r).strip(" |") for s in read.sheets(f) for r in s] if is_table else read.lines(f)
        _plain([(None, line) for line in rows], out)
    else:
        _tables(read.sheets(f), record_type, mapping, saved, out)


def _plain(lines: list[tuple[int | None, str]], out: Parsed) -> None:
    for row_no, (page_no, line) in enumerate(lines, 1):
        if line.strip():
            out.rows_read += 1
            out.add(row_no, line, {"text": line}, page_no)


# -- tables ------------------------------------------------------------------------------------------


def _find_table(
    sheets: list[read.Rows], record_type: str, mapping: dict[str, int] | None, saved: Sequence[Layout]
) -> tuple[read.Rows, int, dict[str, int]] | None:
    for rows in sheets:  # a layout the officer confirmed comes before guessing
        for index, row in enumerate(rows[:50]):
            keys = [header_key(c) for c in row]
            while keys and not keys[-1]:
                keys.pop()
            for header, columns in saved:
                if keys == header:
                    return rows, index, columns
    for rows in sheets:
        for index, row in enumerate(rows[:50]):
            if mapping is None:
                found = column_map(record_type, row)
                if is_complete(record_type, found):
                    return rows, index, found
            elif sum(bool(c) for c in row) > max(mapping.values()) // 2 and len(row) > max(mapping.values()):
                return rows, index, mapping
    return None


def _tables(
    sheets: list[read.Rows],
    record_type: str,
    mapping: dict[str, int] | None,
    saved: Sequence[Layout],
    out: Parsed,
) -> None:
    table = _find_table(sheets, record_type, mapping, saved)
    if table is None:
        if not any(c for rows in sheets for row in rows for c in row):
            raise read.ReadError("empty_file")
        rows = max(sheets, key=len)
        widest = max(range(min(len(rows), 50)), key=lambda i: (sum(bool(c) for c in rows[i]), -i))
        out.header, out.sample = rows[widest], rows[widest + 1 : widest + 6]
        out.error = "unknown_layout"
        return
    rows, header_at, columns = table
    unread = sum(other is not rows and any(map(any, other)) for other in sheets)
    if unread:
        out.warnings["sheets_not_read"] = unread
    header = rows[header_at]
    while header and not header[-1]:
        header = header[:-1]
    out.header = header
    build = {"cdr": _call, "ipdr": _session, "caf": _subscriber, "bank": _transaction}[record_type]
    context = _context(rows[:header_at])
    for row_no, row in enumerate(rows[header_at + 1 :], 1):
        if not any(row):
            continue
        if [header_key(c) for c in row[: len(header)]] == [header_key(c) for c in header]:
            out.warnings["repeated_header"] += 1
            continue
        out.rows_read += 1
        raw = " | ".join(row[: max(len(header), 1)] if len(row) >= len(header) else row)
        if len(row) < len(header):
            out.reject(row_no, "short_row", raw)
            continue
        values = {name: row[i] if i < len(row) else "" for name, i in columns.items()}
        if any(lost_precision(v) for v in values.values()):
            out.warnings["number_lost_precision"] += 1
        try:
            out.add(row_no, raw, build(values, context))
        except BadValue as e:
            out.reject(row_no, str(e), raw)
    _finish(record_type, out, context)


def _context(above: read.Rows) -> dict[str, str]:
    """Numbers named in the lines above the header: whose statement or call list this is."""
    # Spaces are collapsed and the length is capped, so no line can make these patterns slow.
    text = " ".join(" ".join(c for row in above[:50] for c in row).split())[:4000]
    out = {}
    if m := re.search(r"(?i)\b(?:a/c|acc(?:oun)?t)\.? ?(?:no|number)?\.? ?[:\-]? ?([0-9]{6,20})", text):
        out["account_no"] = m.group(1)
    if m := re.search(r"(?i)\b(?:msisdn|mobile(?: no| number)?|target) ?[:\-]? ?(\+?[0-9]{10,12})", text):
        out["msisdn"] = phone(m.group(1))
    return out


def _iso(value: datetime) -> str:
    return value.isoformat()


def _call(v: Record, context: dict[str, str]) -> Record:
    a, b = phone(v["a_party"]), phone(v["b_party"])
    if not a:
        raise BadValue("missing_caller")
    if not b:
        raise BadValue("missing_called")
    moment = v.get("datetime", "")
    start = when(moment) if moment else when(v.get("date", ""), v.get("time", ""))
    return {
        "msisdn": a,
        "other_party": b,
        "direction": None,
        "call_type": v.get("call_type", "").strip().upper() or None,
        "start_ts": _iso(start),
        "duration_s": seconds(v.get("duration", "")),
        "imei": v.get("imei") or None,
        "imsi": v.get("imsi") or None,
        "cell_id": v.get("cell_id") or None,
        "tower": v.get("tower") or None,
    }


_IP = re.compile(r"(\d{1,3}\.){3}\d{1,3}|[0-9A-Fa-f:]{2,45}(:\d{1,3}(\.\d{1,3}){3})?")


def _ip(value: str) -> str | None:
    text = value.strip()
    if not text or text == "-":
        return None
    if not _IP.fullmatch(text):
        raise BadValue("bad_ip")
    if "." in text and ":" not in text and any(int(p) > 255 for p in text.split(".")):
        raise BadValue("bad_ip")
    return text


def _session(v: Record, context: dict[str, str]) -> Record:
    private_ip, public_ip = _ip(v.get("private_ip", "")), _ip(v.get("public_ip", ""))
    if not (private_ip or public_ip):
        raise BadValue("missing_ip")
    end = v.get("end", "").strip()
    return {
        "subscriber_id": phone(v.get("subscriber_id", "")) or None,
        "private_ip": private_ip,
        "private_port": whole(v.get("private_port", ""), "bad_port", 65535),
        "public_ip": public_ip,
        "public_port": whole(v.get("public_port", ""), "bad_port", 65535),
        "dest_ip": _ip(v.get("dest_ip", "")),
        "dest_port": whole(v.get("dest_port", ""), "bad_port", 65535),
        "start_ts": _iso(when(v["start"])),
        "end_ts": _iso(when(end)) if end else None,
        "bytes_up": whole(v.get("bytes_up", ""), "bad_volume"),
        "bytes_down": whole(v.get("bytes_down", ""), "bad_volume"),
    }


def _day(value: str) -> str | None:
    return when(value).date().isoformat() if value.strip() else None


def _subscriber(v: Record, context: dict[str, str]) -> Record:
    number = phone(v.get("msisdn", ""))
    if not number:
        raise BadValue("missing_number")
    plain = ("name", "father_spouse", "address", "id_type", "id_number", "iccid", "imei_activation")
    return (
        {"msisdn": number}
        | {name: v.get(name, "").strip() or None for name in (*plain, "operator", "circle")}
        | {"dob": _day(v.get("dob", "")), "activation_date": _day(v.get("activation_date", ""))}
    )


def _transaction(v: Record, context: dict[str, str]) -> Record:
    date = v.get("date") or v.get("value_date", "")
    moment = _iso(when(date))
    debit, credit = amount(v.get("debit", "")), amount(v.get("credit", ""))
    if "amount" in v and debit is None and credit is None:
        value = amount(v["amount"])
        kind = (v.get("dr_cr") or v["amount"]).strip().lower()
        if value is not None and kind.endswith(("dr", "d", "debit", "dr.")):
            debit = value.lstrip("-")
        elif value is not None and kind.endswith(("cr", "c", "credit", "cr.")):
            credit = value
        elif value is not None:
            debit, credit = (value.lstrip("-"), None) if value.startswith("-") else (None, value)
    # a zero in the other column means "none"
    if debit is not None and credit is not None:
        debit = None if Decimal(debit) == 0 else debit
        credit = None if Decimal(credit) == 0 else credit
    if debit is None and credit is None:
        raise BadValue("missing_amount")
    narration = v.get("narration", "").strip()
    return {
        "account_no": context.get("account_no"),
        "txn_ts": moment,
        "narration": narration,
        "debit": debit,
        "credit": credit,
        "balance": amount(v.get("balance", "")),
    } | counterparty(narration, v.get("mode", ""), v.get("reference", ""))


_MODES = {"UPI": "upi", "NEFT": "neft", "IMPS": "imps", "RTGS": "rtgs", "ATM": "atm", "CASH": "cash"}
_VPA = re.compile(r"(?<![\w.\-])[\w.\-]{2,256}@[A-Za-z][\w.\-]{1,64}")


def counterparty(narration: str, mode: str = "", reference: str = "") -> Record:
    """Who the money went to or came from, as far as the narration says."""
    narration = narration[:1000]
    parts = [p.strip() for p in re.split(r"[/|]", narration)]
    head = (parts[0].split() or [""])[0].upper()
    kind = _MODES.get(mode.strip().upper()) or _MODES.get(head.split("-")[0])
    vpa = _VPA.search(narration)
    digits = [p for p in parts[1:] if re.fullmatch(r"\d{6,22}", p)]
    ref = reference.strip() if re.fullmatch(r"\w{6,30}", reference.strip()) else None
    ref = ref or (digits[0] if digits else None)
    account = next((d for d in digits if d != ref and len(d) >= 9), None)
    name = next(
        (
            p
            for p in parts[1:]
            if re.search("[A-Za-z]{2}", p) and "@" not in p and not re.search(r"\d{4}|ATM", p)
        ),
        None,
    )
    return {
        "mode": kind or "other",
        "counterparty_name": name if head.split()[0:1] != ["ATM"] and head != "SALARY" else None,
        "counterparty_acct": account,
        "counterparty_vpa": vpa.group() if vpa else None,
        "reference_no": ref,
    }


def _finish(record_type: str, out: Parsed, context: dict[str, str]) -> None:
    if record_type == "cdr" and out.records:
        _set_direction(out.records, context.get("msisdn"))
    if record_type == "bank":
        _check_balances(out)


def _way(call_type: str | None) -> str | None:
    text = re.sub(r"[^A-Z]", "", call_type or "")
    if text in ("MOC", "SMSO", "SMSMO", "OUT", "OUTGOING", "CFW"):
        return "out"
    if text in ("MTC", "SMSI", "SMSMT", "IN", "INCOMING"):
        return "in"
    return None


def _set_direction(records: list[Record], named: str | None) -> None:
    """A call list usually belongs to one number. Show every call from that number's side."""
    counts = Counter(n for r in records for n in {r["msisdn"], r["other_party"]})
    owner, seen = counts.most_common(1)[0]
    if named in counts:
        owner, seen = named, counts[named]
    if named not in counts and sum(n == seen for n in counts.values()) > 1:
        owner = ""  # nothing says whose list this is: the calling number stays first
    if seen < 0.9 * len(records):
        return  # several targets in one file: the calling number stays first
    for r in records:
        if not owner:
            r["direction"] = _way(r["call_type"])
        elif r["msisdn"] == owner:
            # A "target number" layout always names the owner first: the call type says which way it went.
            r["direction"] = _way(r["call_type"]) or "out"
        elif r["other_party"] == owner:
            r["msisdn"], r["other_party"], r["direction"] = owner, r["msisdn"], _way(r["call_type"]) or "in"


def _check_balances(out: Parsed) -> None:
    """A balance that does not follow from the one before points at a missing or altered row."""
    previous: tuple[int, Decimal] | None = None
    for r in out.records:
        if r["balance"] is None:
            previous = None
            continue
        balance = Decimal(r["balance"])
        if previous and r["row_no"] == previous[0] + 1:
            expected = previous[1] + Decimal(r["credit"] or 0) - Decimal(r["debit"] or 0)
            if expected != balance:
                out.warnings["balance_mismatch"] += 1
        previous = (r["row_no"], balance)


# -- PDF -----------------------------------------------------------------------------------------------

_STATEMENT_LINE = re.compile(
    r"(?P<date>\d{1,2}[-/ ](?:\d{1,2}|[A-Za-z]{3})[-/ ]\d{2,4}(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?)\s+"
    r"(?P<text>.*?)\s+(?P<numbers>(?:-?[\d,]+\.\d{2}(?:\s?(?:Cr|Dr))?\s*){2,3})"
)
_STARTS_WITH_DATE = re.compile(r"\d{1,2}[-/](\d{1,2}|[A-Za-z]{3})[-/]\d{2,4}\b")


def _statement_pages(pages: list[list[str]], out: Parsed) -> None:
    context = _context([[line] for page in pages for line in page if not _STARTS_WITH_DATE.match(line)])
    credit_first = False
    previous: Decimal | None = None
    row_no = 0
    for page_no, page in enumerate(pages, 1):
        for line in (text.strip() for text in page):
            columns = column_map("bank", line.split())
            if "debit" in columns and "credit" in columns:
                credit_first = columns["credit"] < columns["debit"]
                continue
            if not _STARTS_WITH_DATE.match(line):
                continue
            row_no += 1
            out.rows_read += 1
            m = _STATEMENT_LINE.fullmatch(line)
            if not m:
                out.reject(row_no, "unreadable_line", line, page_no)
                continue
            numbers = re.findall(r"-?[\d,]+\.\d{2}", m["numbers"])
            try:
                balance = Decimal(numbers[-1].replace(",", ""))
                values = {"date": m["date"], "narration": m["text"], "balance": numbers[-1]}
                if len(numbers) == 3:
                    first, second = numbers[0], numbers[1]
                    values["debit"], values["credit"] = (second, first) if credit_first else (first, second)
                elif previous is None:
                    raise BadValue("unknown_direction")  # one amount and no earlier balance to compare
                else:
                    values["debit" if balance < previous else "credit"] = numbers[0]
                out.add(row_no, line, _transaction(values, context), page_no)
                previous = balance
            except BadValue as e:
                out.reject(row_no, str(e), line, page_no)
    if not row_no:
        raise read.ReadError("unknown_layout")
    _check_balances(out)


def _form_pages(pages: list[list[str]], out: Parsed) -> None:
    """Application forms written as "Name: value" lines. A repeated name starts the next subscriber."""
    values: dict[str, str] = {}
    raw: list[str] = []
    first_page = 1

    def finish() -> None:
        nonlocal values, raw
        if "msisdn" in values and "name" in values:
            out.rows_read += 1
            try:
                out.add(out.rows_read, " | ".join(raw), _subscriber(values, {}), first_page)
            except BadValue as e:
                out.reject(out.rows_read, str(e), " | ".join(raw), first_page)
        values, raw = {}, []

    for page_no, page in enumerate(pages, 1):
        for line in page:
            label, _, value = line.partition(":")
            found = column_map("caf", [label]) if value.strip() else {}
            for name in found:
                if name in values:
                    finish()
                if not values:
                    first_page = page_no
                values[name] = value.strip()
                raw.append(line.strip())
    finish()
    if not out.rows_read:
        raise read.ReadError("unknown_layout")
