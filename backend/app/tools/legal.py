"""Legal provisions, only when the officer asks, from a fixed list (FR-10.1, 10.2)."""

from functools import cache
from typing import Any

import yaml

from app.config import RESOURCE_ROOT
from app.tools import calls as call_tools
from app.tools import identity, money
from app.tools.base import Context, Result


@cache
def hints() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(
        (RESOURCE_ROOT / "config" / "legal_hints.yaml").read_text(encoding="utf-8")
    )
    return data


def legal_hints(ctx: Context, pattern: str = "rapid_transfers", file: str | None = None) -> Result:
    """The provisions listed for a finding, with the records that make up the finding."""
    finding = {
        "rapid_transfers": lambda: money.rapid_transfers(ctx, file=file),
        "round_amounts": lambda: money.round_amounts(ctx, file=file),
        "shared_identity": lambda: identity.shared_identity(ctx),
        "forwarding": lambda: call_tools.forwarding(ctx),
    }[pattern]()
    provisions = hints()["patterns"].get(pattern, [])
    if finding.empty or not provisions:
        return Result(params={"pattern": pattern})
    values = {
        "pattern": pattern,
        "count": finding.values.get("count", len(finding.rows)),
        "provisions": provisions,
    }
    return Result(
        values, finding.rows, finding.params | {"pattern": pattern, "list_version": hints()["version"]}
    )
