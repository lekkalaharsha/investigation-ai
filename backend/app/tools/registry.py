"""The fixed list of tools a plan may name, with the arguments each one takes."""

from collections.abc import Callable
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.tools import calls, identity, legal, money, overview
from app.tools.base import Context, Result

_NUMBER = r"^\d{10,15}$"


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(Args):
    pass


class CallArgs(Args):
    number: str | None = Field(
        None, pattern=_NUMBER, description="whose call records; leave out for the main number"
    )
    with_number: str | None = Field(None, pattern=_NUMBER, description="only calls with this other number")
    file: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    weekend: bool = False


class TopArgs(CallArgs):
    n: int | None = Field(None, ge=1, le=50)


class ImeiArgs(CallArgs):
    imei: str = Field(pattern=r"^\d{14,16}$")


class TowerArgs(Args):
    date_from: date = Field(description="the day asked about")
    number: str | None = Field(None, pattern=_NUMBER)


class NumberArgs(Args):
    number: str = Field(pattern=_NUMBER)


class SharedArgs(Args):
    imei: str | None = Field(None, pattern=r"^\d{14,16}$")


class IpdrArgs(Args):
    ip: str = Field(pattern=r"^[0-9a-fA-F.:]{3,45}$")
    at: datetime = Field(description="local date and time")
    port: int | None = Field(None, ge=1, le=65535)


class BankArgs(Args):
    file: str | None = None
    account: str | None = Field(None, pattern=r"^\d{6,22}$")
    date_from: date | None = None
    date_to: date | None = None


class AmountArgs(BankArgs):
    kind: Literal["credit", "debit"] = "credit"


class CallBankArgs(BankArgs):
    min_amount: float | None = Field(None, ge=0)


class CrossArgs(Args):
    number: str | None = Field(None, pattern=_NUMBER)


class LegalArgs(Args):
    pattern: Literal["rapid_transfers", "round_amounts", "shared_identity", "forwarding"] = "rapid_transfers"
    file: str | None = None


class Tool:
    def __init__(
        self,
        run: Callable[..., Result],
        args: type[Args],
        about: str,
        *,
        pattern: bool = False,
        legal: bool = False,
    ) -> None:
        self.run, self.args, self.about = run, args, about
        self.pattern, self.legal = pattern, legal  # a pattern is shown as an indicator to verify


TOOLS: dict[str, Tool] = {
    "record_count": Tool(
        calls.record_count, CallArgs, "how many call records (filters: number, dates, weekend)"
    ),
    "top_contacts": Tool(calls.top_contacts, TopArgs, "who a number was in contact with most, and how often"),
    "night_activity": Tool(
        calls.night_activity, CallArgs, "records in the night hours (2 am to 4 am)", pattern=True
    ),
    "busiest_day": Tool(calls.busiest_day, CallArgs, "the day with the most records"),
    "first_last": Tool(calls.first_last, CallArgs, "first and last record times (set date_from and date_to)"),
    "unique_repeat": Tool(calls.unique_repeat, CallArgs, "how many different and repeat contacts"),
    "forwarding": Tool(calls.forwarding, CallArgs, "call forwarding records", pattern=True),
    "spikes": Tool(calls.spikes, CallArgs, "days with unusually high activity", pattern=True),
    "imei_seen": Tool(calls.imei_seen, ImeiArgs, "from which date a handset IMEI appears in call records"),
    "tower_on": Tool(calls.tower_on, TowerArgs, "which tower or location on a given day"),
    "ipdr_lookup": Tool(
        identity.ipdr_lookup, IpdrArgs, "which subscriber used a public IP (and port) at a time"
    ),
    "subscriber": Tool(identity.subscriber, NumberArgs, "registered subscriber name of a number (CAF)"),
    "shared_identity": Tool(
        identity.shared_identity, SharedArgs, "numbers sharing a handset or identity document", pattern=True
    ),
    "number_profile": Tool(identity.number_profile, NumberArgs, "everything known about one number"),
    "rapid_transfers": Tool(
        money.rapid_transfers, BankArgs, "money received and quickly sent on", pattern=True
    ),
    "round_amounts": Tool(money.round_amounts, BankArgs, "transfers in round amounts", pattern=True),
    "amount_total": Tool(money.amount_total, AmountArgs, "total credited or debited (set dates for a month)"),
    "largest_transaction": Tool(money.largest_transaction, AmountArgs, "the largest debit or credit"),
    "transactions_on": Tool(
        money.transactions_on, BankArgs, "what happened in an account on a date; balance"
    ),
    "call_before_credit": Tool(
        money.call_before_credit, CallBankArgs, "large credits shortly preceded by a call", pattern=True
    ),
    "next_steps": Tool(overview.next_steps, NoArgs, "what to do next; gaps and leads"),
    "case_summary": Tool(overview.case_summary, NoArgs, "summary of all evidence in the case"),
    "cross_case": Tool(overview.cross_case, CrossArgs, "identifiers also seen in the officer's other cases"),
    "legal_hints": Tool(
        legal.legal_hints,
        LegalArgs,
        "legal provisions, only when the officer asks about law or sections",
        legal=True,
    ),
}


class PlanError(Exception):
    pass


def run_tool(ctx: Context, name: str, args: dict[str, Any]) -> Result:
    tool = TOOLS.get(name)
    if tool is None:
        raise PlanError("unknown_tool")
    try:
        checked = tool.args.model_validate(args)
    except ValidationError as e:
        raise PlanError("bad_arguments") from e
    return tool.run(ctx, **{k: v for k, v in checked if v is not None})
