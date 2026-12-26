"""Who is behind a number or an address: subscriber forms and internet records (FR-8.1, 8.3)."""

from datetime import datetime
from typing import Any

from app.tools import calls as call_tools
from app.tools.base import Context, Result

_CAF = (
    "r.msisdn, r.name, r.father_spouse, r.dob, r.address, r.id_type, r.id_number, r.imei_activation,"
    " r.activation_date, r.operator"
)
_CAF_FIELDS = (
    "msisdn",
    "name",
    "address",
    "id_type",
    "id_number",
    "imei_activation",
    "activation_date",
    "operator",
)
_IPDR = (
    "r.subscriber_id, r.private_ip, r.public_ip, r.public_port, r.dest_ip, r.dest_port,"
    " r.start_ts AT TIME ZONE :tz AS at, r.end_ts AT TIME ZONE :tz AS ended"
)
_IPDR_FIELDS = ("subscriber_id", "public_ip", "public_port", "dest_ip", "at", "ended")


def _forms(ctx: Context, where: str, args: dict[str, Any]) -> list[Any]:
    return ctx.records("caf_subscribers", _CAF, [where], args)


def subscriber(ctx: Context, number: str) -> Result:
    rows = _forms(ctx, "r.msisdn = :n", {"n": number})
    values = {"number": number, "names": sorted({r["name"] for r in rows if r["name"]})} if rows else {}
    return Result(values, [ctx.row(r, *_CAF_FIELDS) for r in rows], {"number": number})


def shared_identity(ctx: Context, imei: str | None = None) -> Result:
    """Numbers whose forms share a handset or an identity document."""
    rows = ctx.records("caf_subscribers", _CAF)
    groups = []
    for column, label in (("imei_activation", "imei"), ("id_number", "id")):
        by_value: dict[str, list[Any]] = {}
        for r in rows:
            if r[column]:
                by_value.setdefault(r[column], []).append(r)
        for value, members in by_value.items():
            numbers = sorted({m["msisdn"] for m in members})
            wanted = imei is None or (label == "imei" and value == imei)
            if wanted and len(numbers) > 1:
                groups.append({"kind": label, "value": value, "numbers": numbers, "rows": members})
    cited = {(m["file"], m["row_no"]): m for g in groups for m in g["rows"]}
    return Result(
        {"groups": [{k: g[k] for k in ("kind", "value", "numbers")} for g in groups]} if groups else {},
        [ctx.row(m, *_CAF_FIELDS) for m in cited.values()],
        {"imei": imei} if imei else {},
    )


def ipdr_lookup(ctx: Context, ip: str, at: datetime, port: int | None = None) -> Result:
    """IP + port + time. Without the port, a shared (CGNAT) address has many candidates."""
    where = ["r.public_ip = :ip", "r.start_ts AT TIME ZONE :tz <= :at",
             "coalesce(r.end_ts, r.start_ts) AT TIME ZONE :tz >= :at"]  # fmt: skip
    args: dict[str, Any] = {"ip": ip, "at": at}
    if port is not None:
        where.append("r.public_port = :port")
        args["port"] = port
    rows = ctx.records("ipdr_sessions", _IPDR, where, args)
    candidates = sorted({r["subscriber_id"] for r in rows if r["subscriber_id"]})
    values: dict[str, Any] = {}
    if rows:
        values = {"candidates": len(candidates), "port_given": port is not None}
        if port is not None:
            values["subscribers"] = candidates
    return Result(values, [ctx.row(r, *_IPDR_FIELDS) for r in rows], {"ip": ip, "port": port, "at": at})


def number_profile(ctx: Context, number: str) -> Result:
    """Everything this case holds about one number."""
    subject = call_tools.subject(ctx)
    contact = number != subject
    calls, _ = call_tools.calls(ctx, with_number=number) if contact else call_tools.calls(ctx, number=number)
    forms = _forms(ctx, "r.msisdn = :n", {"n": number})
    sessions = ctx.records("ipdr_sessions", _IPDR, ["r.subscriber_id = :n"], {"n": number})
    if not (calls or forms or sessions or (contact and call_tools.calls(ctx, number=number)[0])):
        return Result(params={"number": number})
    values: dict[str, Any] = {
        "number": number,
        "call_records": len(calls),
        "internet_sessions": len(sessions),
    }
    if calls:
        values |= {"first": calls[0]["at"], "last": calls[-1]["at"]}
        if contact:
            values["with"] = subject
    own: list[Any] = []
    if contact:  # a second target may have a call list of their own in this case
        own, _ = call_tools.calls(ctx, number=number)
        if own:
            values["own_records"] = len(own)
    if forms:
        values["names"] = sorted({r["name"] for r in forms if r["name"]})
    rows = (
        [ctx.row(r, *_CAF_FIELDS) for r in forms]
        + [ctx.row(r, "msisdn", "other_party", "at", "call_type") for r in [*calls, *own]]
        + [ctx.row(r, *_IPDR_FIELDS) for r in sessions]
    )
    return Result(values, rows, {"number": number})
