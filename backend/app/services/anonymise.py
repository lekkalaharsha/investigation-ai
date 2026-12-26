"""Anonymised export of parsed records (FR-15.6). There is no export of the originals.

Allow-list by column: a column is kept as it is, replaced by a token, or left out. A column that is
not named here is left out, so a new column cannot leak by being forgotten. Free text (narrations, raw
lines, notes) is always left out. The token key is random for each export and is not stored.
"""

import csv
import hashlib
import hmac
import io
import re
import secrets
import zipfile
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Engine, text

from app.services.audit import AuditLog
from app.services.auth import Principal
from app.services.cases import as_officer

_KEEP = {
    "row_no", "start_ts", "end_ts", "txn_ts", "duration_s", "debit", "credit", "balance",
    "bytes_up", "bytes_down", "private_port", "public_port", "dest_port", "activation_date",
}  # fmt: skip
_WORDS = {"direction", "call_type", "mode"}  # kept only when they look like a code
_TOKENS = {
    "case_id": "CASE", "file_id": "FILE",
    "msisdn": "PH", "other_party": "PH", "subscriber_id": "PH",
    "imei": "IMEI", "imei_activation": "IMEI", "imsi": "IMSI", "iccid": "SIM",
    "account_no": "ACC", "counterparty_acct": "ACC", "counterparty_vpa": "VPA", "reference_no": "REF",
    "name": "NAME", "father_spouse": "NAME", "counterparty_name": "NAME",
    "address": "ADDR", "id_number": "ID", "private_ip": "IP", "public_ip": "IP", "dest_ip": "IP",
    "cell_id": "CELL", "tower": "TOWER",
}  # fmt: skip
TABLES = ("cdr_records", "ipdr_sessions", "caf_subscribers", "bank_transactions")
# A fixed list, not a pattern: a mis-mapped column could put a name here.
_CODES = {
    "IN",
    "OUT",
    "INCOMING",
    "OUTGOING",
    "MOC",
    "MTC",
    "SMSO",
    "SMSI",
    "SMSMO",
    "SMSMT",
    "SMSIN",
    "SMSOUT",
    "SMS",
    "VOICE",
    "CALL",
    "DATA",
    "CFW",
    "CFU",
    "CF",
    "FORWARD",
    "UPI",
    "IMPS",
    "NEFT",
    "RTGS",
    "ATM",
    "CASH",
    "CHEQUE",
    "POS",
    "CARD",
    "DEBIT",
    "CREDIT",
    "CR",
    "DR",
}


def tokenise(row: dict[str, Any], key: bytes) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for column, value in row.items():
        if value is None:
            continue
        if column in _KEEP:
            out[column] = value
        elif column in _WORDS:
            # Only the listed code is written, never the cell itself: "UPI/<number>" must not pass as "UPI".
            code = re.sub(r"[\s_-]", "", str(value)).upper()
            out[column] = code if code in _CODES else ""
        elif prefix := _TOKENS.get(column):
            # The same value gets the same token wherever it appears, so links between records remain.
            digest = hmac.new(key, f"{prefix}:{str(value).strip().lower()}".encode(), hashlib.sha256)
            out[column] = f"{prefix}-{digest.hexdigest()[:12]}"
    return out


def export(engine: Engine, audit: AuditLog, admin: Principal) -> tuple[str, bytes]:
    key = secrets.token_bytes(32)
    buffer = io.BytesIO()
    total = 0
    with as_officer(engine, admin.user_id) as c, zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for table in TABLES:
            found = c.execute(text("SELECT rows_for_anonymising(:t)"), {"t": table}).scalars()
            rows = [tokenise(r, key) for r in found]
            total += len(rows)
            columns = sorted({k for r in rows for k in r})
            sheet = io.StringIO()
            writer = csv.DictWriter(sheet, columns)
            writer.writeheader()
            writer.writerows(rows)
            z.writestr(f"{table}.csv", sheet.getvalue())
        audit.append("anonymised_export", user_id=admin.user_id, payload={"rows": total})
    return f"anonymised_{datetime.now(UTC):%Y%m%d_%H%M%S}.zip", buffer.getvalue()
