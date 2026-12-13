"""Capture auditable V2 reserve snapshots and run an indicative, read-only AMM replay."""

from __future__ import annotations

import argparse
import json
import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from bsc_lifecycle.codec import decode
from bsc_lifecycle.paper import ENTRY_SECONDS, HOLD_SECONDS, MAX_DELAY_SECONDS, Opportunity, compare

WBNB = "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c"
SCHEMA = """
CREATE TABLE IF NOT EXISTS shadow_funding(
    pool TEXT PRIMARY KEY, token TEXT NOT NULL, funded_at INTEGER NOT NULL, received_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS shadow_snapshots(
    pool TEXT NOT NULL, end_block INTEGER NOT NULL, covered_at INTEGER NOT NULL, received_at INTEGER NOT NULL,
    reserve_quote TEXT NOT NULL, reserve_token TEXT NOT NULL, net_buy TEXT NOT NULL,
    PRIMARY KEY(pool,end_block)
);
"""


@dataclass(frozen=True)
class Snapshot:
    covered_at: int
    received_at: int
    reserve_quote: int
    reserve_token: int
    net_buy: int


def record(
    db: sqlite3.Connection,
    stream: str,
    cursor: int,
    end: int,
    covered_at: int,
    received_at: int,
    logs: list[dict[str, Any]],
) -> None:
    """Ingest only the committed, contiguous range; receipt time is a conservative upper bound."""
    pools = db.execute(
        """SELECT p.address,p.token0,p.token1,l.block,f.funded_at
        FROM pools p JOIN research_launches l ON p.address=l.pool
        JOIN entities e ON p.address=e.address LEFT JOIN shadow_funding f ON f.pool=p.address
        WHERE e.stream=? AND p.kind='pool_v2' AND (p.token0=? OR p.token1=?) AND l.block<=?""",
        (stream, WBNB, WBNB, end),
    ).fetchall()
    logs_by_pool: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for log in logs:
        logs_by_pool[log["address"].lower()].append(log)
    for pool, token0, token1, migration, existing_funding in pools:
        funded_at = existing_funding
        quote_first = token0 == WBNB
        if funded_at is None and migration <= cursor:
            # The migration block was not captured in shadow; do not invent the opening reserve.
            continue
        expires = ENTRY_SECONDS + HOLD_SECONDS + 2 * MAX_DELAY_SECONDS
        if funded_at is not None and covered_at > funded_at + expires:
            continue
        previous = db.execute(
            """SELECT reserve_quote,reserve_token,net_buy FROM shadow_snapshots
            WHERE pool=? AND end_block=?""",
            (pool, cursor),
        ).fetchone()
        if funded_at is not None and previous is None:
            continue
        rq, rt, net = (int(x) for x in previous) if previous else (0, 0, 0)
        valid = True
        for log in logs_by_pool[pool]:
            if int(log["blockNumber"], 16) < migration:
                continue
            ts = int(log["blockTimestamp"], 16)
            try:
                d = decode(log, "pool_v2")
            except (ValueError, KeyError, TypeError, IndexError, OverflowError):
                valid = False
                break
            if d["event"] == "Sync":
                r0, r1 = int(d["reserve0"]), int(d["reserve1"])
                rq, rt = (r0, r1) if quote_first else (r1, r0)
                if funded_at is None and min(rq, rt) > 0:
                    funded_at = ts
            elif d["event"] == "Swap" and funded_at is not None and ts <= funded_at + ENTRY_SECONDS:
                side = 0 if quote_first else 1
                net += int(d[f"amount{side}In"]) - int(d[f"amount{side}Out"])
        if not valid or funded_at is None:
            continue
        db.execute(
            "INSERT OR IGNORE INTO shadow_funding VALUES (?,?,?,?)",
            (pool, token1 if quote_first else token0, funded_at, received_at),
        )
        db.execute(
            "INSERT INTO shadow_snapshots VALUES (?,?,?,?,?,?,?)",
            (pool, end, covered_at, received_at, str(rq), str(rt), str(net)),
        )


def amount_out(amount: int, reserve_in: int, reserve_out: int) -> int:
    if min(amount, reserve_in, reserve_out) <= 0:
        return 0
    after_fee = amount * 9975
    return after_fee * reserve_out // (reserve_in * 10000 + after_fee)


def quotes(
    pool_data: list[Snapshot],
    token: str,
    funded: int,
    received: int,
    stake: int,
    gas: int,
    tax_bps: int,
) -> Opportunity:
    decision = funded + ENTRY_SECONDS

    def fresh(s: Snapshot) -> bool:
        return 0 <= s.received_at - s.covered_at <= MAX_DELAY_SECONDS

    signal = next(
        (
            s
            for s in reversed(pool_data)
            if fresh(s) and decision - MAX_DELAY_SECONDS <= s.covered_at <= s.received_at <= decision
        ),
        None,
    )
    entry = next((s for s in pool_data if fresh(s) and decision <= s.received_at <= decision + MAX_DELAY_SECONDS), None)
    entry_time = entry.received_at if entry else decision
    due = entry_time + HOLD_SECONDS
    close = next((s for s in pool_data if fresh(s) and due <= s.received_at <= due + MAX_DELAY_SECONDS), None)
    state, cash = "unverifiable", None
    # Cap intended position to 0.25% of the observed quote reserve; never infer a fill from spot.
    if signal and entry and close and stake * 400 <= entry.reserve_quote:
        buy = amount_out(stake, entry.reserve_quote, entry.reserve_token) * (10_000 - tax_bps) // 10_000
        if buy > 0:
            sell = buy * (10_000 - tax_bps) // 10_000
            cash = amount_out(sell, close.reserve_token, close.reserve_quote)
            state = "modeled"
    return Opportunity(
        token,
        WBNB,
        funded,
        received,
        signal.covered_at if signal else 0,
        signal.received_at if signal else 0,
        signal.net_buy if signal else 0,
        entry_time,
        close.received_at if close else None,
        stake,
        cash,
        gas,
        state,
    )


def report(db: sqlite3.Connection, *, stake: int, gas: int, tax_bps: int) -> dict[str, object]:
    if stake <= 0 or gas < 0 or not 0 <= tax_bps < 10_000:
        raise ValueError("invalid scenario amounts")
    rows, seen = [], set()
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='shadow_funding'").fetchone():
        for pool, token, funded, received in db.execute(
            "SELECT pool,token,funded_at,received_at FROM shadow_funding ORDER BY received_at,pool"
        ):
            if token in seen:
                continue
            seen.add(token)
            snapshots = [
                Snapshot(c, r, int(q), int(t), int(n))
                for c, r, q, t, n in db.execute(
                    """SELECT covered_at,received_at,reserve_quote,reserve_token,net_buy
                    FROM shadow_snapshots WHERE pool=? ORDER BY received_at,end_block""",
                    (pool,),
                )
            ]
            rows.append(quotes(snapshots, token, funded, received, stake, gas, tax_bps))
    return {
        "execution_verified": False,
        "scenario": {"stake_wei": stake, "gas_wei": gas, "tax_bps_per_leg": tax_bps},
        "funded_tokens_observed": len(rows),
        "estimated_round_trips": sum(row.pnl(allow_modeled=True) is not None for row in rows),
        "comparison": compare(rows, allow_modeled=True),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--stake-wei", required=True, type=int)
    parser.add_argument("--gas-wei", required=True, type=int)
    parser.add_argument("--tax-bps", required=True, type=int)
    args = parser.parse_args()
    uri = args.database.resolve().as_uri() + "?mode=ro"
    with sqlite3.connect(uri, uri=True) as db:
        result = report(db, stake=args.stake_wei, gas=args.gas_wei, tax_bps=args.tax_bps)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
