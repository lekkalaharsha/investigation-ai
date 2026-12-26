"""Call records: counts, rankings, windows and patterns (FR-8.1, 8.2, 8.4)."""

import statistics
from collections import Counter
from datetime import date
from typing import Any

from sqlalchemy import text

from app.tools.base import Context, Result

_LOCAL = "r.start_ts AT TIME ZONE :tz"
_COLUMNS = f"r.msisdn, r.other_party, r.direction, r.call_type, {_LOCAL} AS at, r.duration_s, r.imei, r.tower, r.cell_id"


def subject(ctx: Context, number: str | None = None) -> str | None:
    """The number a question is about: the one named, else the number with the most call records."""
    if number:
        return number
    found = ctx.conn.execute(
        text(
            "SELECT msisdn FROM cdr_records WHERE case_id = CAST(:c AS uuid)"
            " GROUP BY msisdn ORDER BY count(*) DESC, msisdn LIMIT 1"
        ),
        {"c": ctx.case_id},
    ).scalar()
    return str(found) if found else None


def calls(
    ctx: Context,
    number: str | None = None,
    file: str | None = None,
    with_number: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    weekend: bool = False,
    hours: tuple[int, int] | None = None,
) -> tuple[list[Any], dict[str, Any]]:
    """The call records a question is about, and how they were chosen."""
    number = subject(ctx, number)
    where = ["r.msisdn = :number"]
    args: dict[str, Any] = {"number": number}
    params: dict[str, Any] = {"number": number}
    for name, value, clause in (
        ("file", file, "f.rel_path = :file"),
        ("with_number", with_number, "r.other_party = :with_number"),
        ("date_from", date_from, f"({_LOCAL})::date >= :date_from"),
        ("date_to", date_to, f"({_LOCAL})::date <= :date_to"),
    ):
        if value is not None:
            where.append(clause)
            args[name] = params[name] = value
    if weekend:
        where.append(f"extract(isodow FROM {_LOCAL}) >= 6")
        params["weekend"] = True
    if hours:
        where.append(f"extract(hour FROM {_LOCAL}) >= :h0 AND extract(hour FROM {_LOCAL}) < :h1")
        args["h0"], args["h1"] = hours
        params["hours"] = f"{hours[0]:02d}:00-{hours[1]:02d}:00"
    rows = ctx.records("cdr_records", _COLUMNS, where, args, "r.start_ts, f.rel_path, r.row_no")
    return rows, params


def _cite(ctx: Context, rows: list[Any]) -> list[Any]:
    return [
        ctx.row(r, "msisdn", "other_party", "call_type", "at", "duration_s", "imei", "tower") for r in rows
    ]


def record_count(ctx: Context, **filters: Any) -> Result:
    rows, params = calls(ctx, **filters)
    return Result({"count": len(rows)} if rows else {}, _cite(ctx, rows), params)


def top_contacts(ctx: Context, n: int | None = None, **filters: Any) -> Result:
    rows, params = calls(ctx, **filters)
    ranked = sorted(Counter(r["other_party"] for r in rows).items(), key=lambda x: (-x[1], x[0]))
    top = ranked[: n or ctx.rules.top_n_default]
    named = {number for number, _ in top}
    return Result(
        {"top": [{"number": number, "count": count} for number, count in top]} if top else {},
        _cite(ctx, [r for r in rows if r["other_party"] in named]),
        params | {"n": len(top)},
    )


def night_activity(ctx: Context, **filters: Any) -> Result:
    window = ctx.rules.night_window
    rows, params = calls(ctx, hours=(window.start_hour, window.end_hour), **filters)
    return Result({"count": len(rows)} if rows else {}, _cite(ctx, rows), params)


def busiest_day(ctx: Context, **filters: Any) -> Result:
    rows, params = calls(ctx, **filters)
    if not rows:
        return Result(params=params)
    day, count = sorted(Counter(r["at"].date() for r in rows).items(), key=lambda x: (-x[1], x[0]))[0]
    return Result(
        {"date": day, "count": count}, _cite(ctx, [r for r in rows if r["at"].date() == day]), params
    )


def first_last(ctx: Context, **filters: Any) -> Result:
    rows, params = calls(ctx, **filters)
    if not rows:
        return Result(params=params)
    return Result({"first": rows[0]["at"], "last": rows[-1]["at"]}, _cite(ctx, [rows[0], rows[-1]]), params)


def unique_repeat(ctx: Context, **filters: Any) -> Result:
    rows, params = calls(ctx, **filters)
    counts = Counter(r["other_party"] for r in rows)
    values = {"unique": len(counts), "repeat": sum(c > 1 for c in counts.values())}
    return Result(values if rows else {}, _cite(ctx, rows), params)


def forwarding(ctx: Context, **filters: Any) -> Result:
    rows, params = calls(ctx, **filters)
    hit = [r for r in rows if (r["call_type"] or "").upper() in ("CFW", "CF", "FORWARD", "FORWARDED")]
    return Result({"count": len(hit)} if hit else {}, _cite(ctx, hit), params)


def spikes(ctx: Context, **filters: Any) -> Result:
    rows, params = calls(ctx, **filters)
    per_day = Counter(r["at"].date() for r in rows)
    if not per_day:
        return Result(params=params)
    counts = list(per_day.values())
    spread = statistics.pstdev(counts)
    threshold = statistics.mean(counts) + ctx.rules.spike.sigma * spread
    days = sorted(
        d for d, c in per_day.items() if spread > 0 and c >= threshold
    )  # flat activity has no spike
    params |= {"sigma": ctx.rules.spike.sigma, "threshold": round(threshold, 1)}
    return Result(
        {"days": [{"date": d, "count": per_day[d]} for d in days]} if days else {},
        _cite(ctx, [r for r in rows if r["at"].date() in days]),
        params,
    )


def imei_seen(ctx: Context, imei: str, **filters: Any) -> Result:
    rows, params = calls(ctx, **filters)
    hit = [r for r in rows if r["imei"] == imei]
    values = {"imei": imei, "first": hit[0]["at"], "last": hit[-1]["at"], "count": len(hit)} if hit else {}
    return Result(values, _cite(ctx, hit), params | {"imei": imei})


def tower_on(ctx: Context, date_from: date, number: str | None = None) -> Result:
    rows, params = calls(ctx, number=number, date_from=date_from, date_to=date_from)
    hit = [r for r in rows if r["tower"] or r["cell_id"]]
    seen = Counter(r["tower"] or r["cell_id"] for r in hit)
    values = {"towers": [{"tower": t, "count": c} for t, c in seen.most_common()]} if hit else {}
    return Result(values, _cite(ctx, hit), params)
