"""The whole case: gaps and leads, summary, links to the officer's other cases (FR-2.4, 9.1-9.3)."""

from collections import Counter
from typing import Any

from sqlalchemy import text

from app.tools import calls as call_tools
from app.tools import identity, money
from app.tools.base import Context, Result, Row


def next_steps(ctx: Context) -> Result:
    """Leads that follow from gaps in the data. Each one names the finding that prompted it."""
    calls, _ = call_tools.calls(ctx)
    forms = ctx.records("caf_subscribers", "r.msisdn")
    with_calls = set(ctx.conn.execute(
        text("SELECT DISTINCT msisdn FROM cdr_records WHERE case_id = CAST(:c AS uuid)"), {"c": ctx.case_id}
    ).scalars())  # fmt: skip
    with_form = {r["msisdn"] for r in forms}
    steps: list[dict[str, Any]] = []
    rows: list[Row] = []
    top = Counter(r["other_party"] for r in calls).most_common(ctx.rules.top_n_default)
    for number, count in top:
        missing = [
            name
            for name, have in (("subscriber_form", with_form), ("call_records", with_calls))
            if number not in have
        ]
        if missing:
            steps.append({"kind": "frequent_contact", "number": number, "count": count, "missing": missing})
            rows += [ctx.row(r, "msisdn", "other_party", "at") for r in calls if r["other_party"] == number][
                :5
            ]
    bank, _ = money.transactions(ctx)
    own = {r["account_no"] for r in bank}
    paid: Counter[str] = Counter()
    for r in bank:
        acct = r["counterparty_acct"]
        if r["debit"] and acct and acct not in own:
            paid[acct] += r["debit"]
    for account, total in paid.most_common(1):
        steps.append({"kind": "recipient_account", "account": account, "total": total})
        rows += [
            ctx.row(r, "counterparty_acct", "debit", "at") for r in bank if r["counterparty_acct"] == account
        ]
    shared = identity.shared_identity(ctx)
    for group in shared.values.get("groups", []):
        steps.append(
            {"kind": f"shared_{group['kind']}", "value": group["value"], "numbers": group["numbers"]}
        )
    rows += shared.rows
    return Result({"steps": steps} if steps else {}, rows)


_KINDS = {
    "cdr_records": "call_records",
    "ipdr_sessions": "internet_sessions",
    "caf_subscribers": "subscriber_forms",
    "bank_transactions": "bank_transactions",
    "other_documents": "text_lines",
}


def case_summary(ctx: Context) -> Result:
    files, rows = [], []
    totals: Counter[str] = Counter()
    for table, kind in _KINDS.items():
        found = ctx.records(table, "r.row_no AS n")
        per_file: dict[str, list[Any]] = {}
        for r in found:
            per_file.setdefault(r["file"], []).append(r)
        for name, members in per_file.items():
            files.append({"file": name, "kind": kind, "count": len(members)})
            rows.append(ctx.row(members[0]))
            totals[kind] += len(members)
    values: dict[str, Any] = {"files": files, "totals": dict(totals)}
    if files:
        number = call_tools.subject(ctx)
        if number:
            top = call_tools.top_contacts(ctx, n=3)
            values |= {"number": number, "top": top.values.get("top", [])}
        values["rapid_transfers"] = money.rapid_transfers(ctx).values.get("count", 0)
    return Result(values if files else {}, rows)


def cross_case(ctx: Context, number: str | None = None) -> Result:
    """Identifiers of this case that also appear in the officer's other cases, with the place on both sides."""
    found = ctx.conn.execute(
        text(
            """
            SELECT a.kind, a.value_norm AS value, f.rel_path AS file, a.row_no, a.page_no, a.case_id::text AS case_id,
                   c.crime_no
            FROM entity_index a
            JOIN files f ON f.id = a.file_id
            JOIN cases c ON c.id = a.case_id
            WHERE a.owner_id = CAST(:owner AS uuid)
              AND (CAST(:number AS text) IS NULL OR a.value_norm = :number)
              AND (a.kind, a.value_norm) IN (
                  SELECT here.kind, here.value_norm FROM entity_index here
                  JOIN entity_index there ON there.owner_id = here.owner_id AND there.kind = here.kind
                       AND there.value_norm = here.value_norm AND there.case_id <> here.case_id
                  WHERE here.case_id = CAST(:case AS uuid))
            ORDER BY a.kind, a.value_norm, (a.case_id <> CAST(:case AS uuid)), f.rel_path, a.row_no
            """
        ),
        {"owner": ctx.owner_id, "case": ctx.case_id, "number": number},
    ).mappings()
    links: dict[tuple[str, str], dict[str, Any]] = {}
    for r in found:
        link = links.setdefault((r["kind"], r["value"]), {"here": [], "there": []})
        link["here" if r["case_id"] == ctx.case_id else "there"].append(r)
    values, rows = [], []
    for (kind, value), link in links.items():
        others = sorted({r["crime_no"] for r in link["there"]})
        values.append({"kind": kind, "value": value, "cases": others})
        for r in [*link["here"][:1], *link["there"][:1]]:
            rows.append(Row(r["case_id"], r["file"], r["row_no"], r["page_no"], {kind: value}))
    return Result({"links": values} if values else {}, rows, {"number": number} if number else {})
