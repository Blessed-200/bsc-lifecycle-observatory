"""Grade normalized BSC observations in paper mode. No network, account or wallet."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

ENTRY_SECONDS = 15 * 60
HOLD_SECONDS = 30 * 60
MAX_DELAY_SECONDS = 30


@dataclass(frozen=True)
class Opportunity:
    token: str
    quote: str
    funding_at: int
    funding_received_at: int
    flow_through: int
    flow_received_at: int
    net_buy: int
    entry_at: int
    exit_at: int | None
    outlay: int
    exit_cash: int | None
    total_gas: int
    state: str

    @property
    def decision_at(self) -> int:
        return self.funding_at + ENTRY_SECONDS

    def signal_available(self) -> bool:
        deadline = self.decision_at
        return (
            0 <= self.funding_at <= self.funding_received_at <= deadline
            and self.funding_at <= self.flow_through <= self.flow_received_at <= deadline
            and deadline - MAX_DELAY_SECONDS <= self.flow_through
        )

    def pnl(self, *, allow_modeled: bool = False) -> int | None:
        """Quote units; upstream simulation must include fee, tax, and price impact."""
        deadline = self.decision_at
        if not self.signal_available() or not deadline <= self.entry_at <= deadline + MAX_DELAY_SECONDS:
            return None
        if self.outlay <= 0 or self.total_gas < 0:
            raise ValueError("invalid amounts")
        if self.state == "buy_reverted":
            if self.exit_cash is not None:
                raise ValueError("reverted entry cannot have exit proceeds")
            return -self.total_gas
        if self.exit_at is None or not self.entry_at + HOLD_SECONDS <= self.exit_at <= (
            self.entry_at + HOLD_SECONDS + MAX_DELAY_SECONDS
        ):
            return None
        if self.state == "sell_reverted":
            if self.exit_cash is not None:
                raise ValueError("reverted exit cannot have proceeds")
            # Conservative mark: the stuck position contributes zero recoverable cash.
            return -self.outlay - self.total_gas
        if (self.state == "settled" or (allow_modeled and self.state == "modeled")) and self.exit_cash is not None:
            if self.exit_cash < 0:
                raise ValueError("negative exit proceeds")
            return self.exit_cash - self.outlay - self.total_gas
        return None


@dataclass
class Tally:
    attempts: int = 0
    pending: int = 0
    net: int = 0
    outlay: int = 0
    trapped: int = 0

    def add(self, row: Opportunity, net: int | None) -> None:
        self.attempts += 1
        if net is None:
            self.pending += 1
            return
        self.net += net
        self.outlay += row.outlay + row.total_gas
        self.trapped += int(row.state == "sell_reverted")

    def view(self) -> dict[str, int | float | None]:
        complete = self.pending == 0
        return {
            "attempts": self.attempts,
            "pending_or_unverifiable": self.pending,
            "trapped": self.trapped,
            "net_quote_units": self.net if complete else None,
            "roi": self.net / self.outlay if complete and self.outlay else None,
        }


def compare(rows: list[Opportunity], *, allow_modeled: bool = False) -> dict[str, object]:
    """Same chronological universe; no quote currencies or future observations mixed."""
    days: dict[tuple[str, str], tuple[Tally, Tally]] = {}
    seen: set[str] = set()
    for row in sorted(rows, key=lambda r: (r.decision_at, r.token)):
        if row.token.lower() in seen:
            raise ValueError("duplicate token in opportunity set")
        seen.add(row.token.lower())
        day = datetime.fromtimestamp(row.decision_at, UTC).date().isoformat()
        base, candidate = days.setdefault((day, row.quote.lower()), (Tally(), Tally()))
        net = row.pnl(allow_modeled=allow_modeled)
        base.add(row, net)
        if row.net_buy > 0 or not row.signal_available():
            candidate.add(row, net)
    return {
        "mode": "amm_scenario_not_execution" if allow_modeled else "paper_only",
        "execution_enabled": False,
        "strategic_advantage_validated": False,
        "days": [
            {"day_utc": day, "quote": quote, "all_eligible": base.view(), "positive_flow": candidate.view()}
            for (day, quote), (base, candidate) in days.items()
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("opportunities", type=Path, help="Verified normalized opportunities (JSONL)")
    args = parser.parse_args()
    with args.opportunities.open() as source:
        rows = [Opportunity(**json.loads(line)) for line in source if line.strip()]
    print(json.dumps(compare(rows), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
