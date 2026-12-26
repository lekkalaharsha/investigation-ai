"""Bank transactions: totals and patterns (FR-8.3, 8.5)."""

from datetime import date, timedelta
from typing import Any

from app.tools import calls as call_tools
from app.tools.base import Context, Result

_LOCAL = "r.txn_ts AT TIME ZONE :tz"
_COLUMNS = (
    f"r.account_no, {_LOCAL} AS at, r.narration, r.debit, r.credit, r.balance, r.mode,"
    " r.counterparty_name, r.counterparty_acct, r.counterparty_vpa, r.reference_no"
)
_FIELDS = ("account_no", "at", "debit", "credit", "balance", "mode", "counterparty_name", "counterparty_acct",
           "counterparty_vpa", "reference_no")  # fmt: skip


def transactions(
    ctx: Context,
    file: str | None = None,
    account: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> tuple[list[Any], dict[str, Any]]:
    where: list[str] = []
    args: dict[str, Any] = {}
    params: dict[str, Any] = {}
    for name, value, clause in (
        ("file", file, "f.rel_path = :file"),
        ("account", account, "r.account_no = :account"),
        ("date_from", date_from, f"({_LOCAL})::date >= :date_from"),
        ("date_to", date_to, f"({_LOCAL})::date <= :date_to"),
    ):
        if value is not None:
            where.append(clause)
            args[name] = params[name] = value
    rows = ctx.records("bank_transactions", _COLUMNS, where, args, "r.txn_ts, f.rel_path, r.row_no")
    return rows, params


def _cite(ctx: Context, rows: list[Any]) -> list[Any]:
    return [ctx.row(r, *_FIELDS) for r in rows]


def rapid_pairs(rows: list[Any], minutes: int, ratio: float) -> list[tuple[Any, Any]]:
    """For each credit, the first debit from the same account soon after and nearly as large."""
    pairs = []
    for i, credit in enumerate(rows):
        if not credit["credit"]:
            continue
        same_moment = [r for r in rows[:i] if r["at"] == credit["at"]]
        for debit in [*rows[i + 1 :], *same_moment]:
            if debit["at"] - credit["at"] > timedelta(minutes=minutes):
                break
            if (
                debit["account_no"] == credit["account_no"]
                and debit["file"] == credit["file"]
                and debit["debit"]
                and float(debit["debit"]) >= ratio * float(credit["credit"])
            ):
                pairs.append((credit, debit))
                break
    return pairs


def date_only(at: Any) -> bool:
    """A statement that gives no time of day: only the date can be compared."""
    return bool((at.hour, at.minute, at.second) == (0, 0, 0))


def rapid_transfers(ctx: Context, **filters: Any) -> Result:
    rule = ctx.rules.rapid_credit_debit
    rows, params = transactions(ctx, **filters)
    pairs = rapid_pairs(rows, rule.minutes, rule.ratio)
    values = {
        "count": len(pairs),
        "pairs": [
            {"at": c["at"], "credit": c["credit"], "debit": d["debit"],
             "minutes": int((d["at"] - c["at"]).total_seconds() // 60)}
            for c, d in pairs
        ],
    }  # fmt: skip
    if any(date_only(c["at"]) or date_only(d["at"]) for c, d in pairs):
        values["day_level"] = True
    return Result(
        values if pairs else {},
        _cite(ctx, [r for pair in pairs for r in pair]),
        params | {"minutes": rule.minutes, "percent": int(rule.ratio * 100)},
    )


def round_amounts(ctx: Context, **filters: Any) -> Result:
    rule = ctx.rules.round_amount
    rows, params = transactions(ctx, **filters)
    hit = []
    for r in rows:
        amount = max(r["debit"] or 0, r["credit"] or 0)
        if (r["mode"] or "").upper() in rule.modes and amount >= rule.minimum and amount % rule.multiple == 0:
            hit.append(r)
    return Result(
        {"count": len(hit)} if hit else {},
        _cite(ctx, hit),
        params | {"multiple": rule.multiple, "minimum": rule.minimum, "modes": "/".join(rule.modes)},
    )


def amount_total(ctx: Context, kind: str = "credit", **filters: Any) -> Result:
    rows, params = transactions(ctx, **filters)
    hit = [r for r in rows if r[kind]]
    values = {"total": sum(r[kind] for r in hit), "count": len(hit), "kind": kind} if hit else {}
    if len(accounts := {r["account_no"] for r in hit}) > 1:
        values["accounts"] = len(accounts)
    return Result(values, _cite(ctx, hit), params | {"kind": kind})


def largest_transaction(ctx: Context, kind: str = "debit", **filters: Any) -> Result:
    rows, params = transactions(ctx, **filters)
    hit = [r for r in rows if r[kind]]
    if not hit:
        return Result(params=params | {"kind": kind})
    best = max(hit, key=lambda r: r[kind])
    return Result({"amount": best[kind], "date": best["at"].date(), "kind": kind}, _cite(ctx, [best]), params)


def transactions_on(ctx: Context, **filters: Any) -> Result:
    rows, params = transactions(ctx, **filters)
    listed = [
        {
            "at": r["at"],
            "debit": r["debit"],
            "credit": r["credit"],
            "balance": r["balance"],
            "mode": r["mode"],
        }
        for r in rows
    ]
    return Result({"transactions": listed, "count": len(rows)} if rows else {}, _cite(ctx, rows), params)


def call_before_credit(ctx: Context, min_amount: float | None = None, **filters: Any) -> Result:
    rule = ctx.rules.call_bank_match
    minimum = min_amount if min_amount is not None else rule.large_credit
    window = timedelta(minutes=rule.window_minutes)
    rows, params = transactions(ctx, **filters)
    phone_rows, _ = call_tools.calls(ctx)
    matched: list[Any] = []
    linked: dict[tuple[str, int], Any] = {}
    for r in rows:
        if not r["credit"] or r["credit"] < minimum:
            continue
        if date_only(r["at"]):
            before = [c for c in phone_rows if c["at"].date() == r["at"].date()]
        else:
            before = [c for c in phone_rows if timedelta(0) <= r["at"] - c["at"] <= window]
        if before:
            matched.append(r)
            linked |= {(c["file"], c["row_no"]): c for c in before}
    values = {
        "count": len(matched),
        "matches": [{"at": r["at"], "credit": r["credit"]} for r in matched],
    }
    if any(date_only(r["at"]) for r in matched):
        values["day_level"] = True
    cited = _cite(ctx, matched) + [ctx.row(c, "msisdn", "other_party", "at") for c in linked.values()]
    return Result(
        values if matched else {},
        cited,
        params | {"window_minutes": rule.window_minutes, "min_amount": minimum},
    )
