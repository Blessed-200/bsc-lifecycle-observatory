import asyncio
import json
from pathlib import Path
from typing import Any, cast

import aiohttp
import pytest

from bsc_lifecycle.codec import EVENTS
from bsc_lifecycle.network import (
    CANARY_ADDRESS,
    CANARY_BLOCK,
    CANARY_BLOCK_HASH,
    CANARY_INDEX,
    CANARY_TOPIC,
    CANARY_TX,
    Reader,
    ReadError,
)
from bsc_lifecycle.shadow import WBNB, Snapshot, quotes, report
from bsc_lifecycle.store import Journal, Store

POOL, TOKEN = ("0x" + i * 40 for i in "12")


class Provider(Reader):
    def __init__(self, journal: Journal, *, fallback: bool) -> None:
        urls = ("https://missing.test", "https://good.test") if fallback else ("https://missing.test",)
        super().__init__(cast(aiohttp.ClientSession, object()), journal, urls)
        self.calls: list[tuple[str, int]] = []

    async def _one(self, url: str, method: str, params: list[Any]) -> Any:
        if method == "eth_chainId":
            return "0x38"
        block = int(params[0]["fromBlock"], 16)
        self.calls.append((url, block))
        if block != CANARY_BLOCK or "missing" in url:
            return []
        return [
            {
                "removed": False,
                "address": CANARY_ADDRESS,
                "blockNumber": hex(CANARY_BLOCK),
                "blockHash": CANARY_BLOCK_HASH,
                "transactionHash": CANARY_TX,
                "logIndex": CANARY_INDEX,
                "topics": [CANARY_TOPIC],
            }
        ]


def test_silent_rpc_is_quarantined_and_no_range_accepted(tmp_path: Path) -> None:
    journal = Journal(tmp_path)
    reader = Provider(journal, fallback=False)
    with pytest.raises(ReadError, match="log control"):
        asyncio.run(reader.rpc("eth_getLogs", [{"fromBlock": "0xff"}]))
    assert reader.calls == [("https://missing.test", CANARY_BLOCK)]
    journal.flush()
    assert json.loads(journal.path.read_text())["passed"] is False


def test_verified_fallback_can_report_a_genuinely_empty_range(tmp_path: Path) -> None:
    reader = Provider(Journal(tmp_path), fallback=True)
    assert asyncio.run(reader.rpc("eth_getLogs", [{"fromBlock": "0xff"}])) == []
    assert reader.calls == [
        ("https://missing.test", CANARY_BLOCK),
        ("https://good.test", CANARY_BLOCK),
        ("https://good.test", 255),
    ]


def pool_log(event: str, block: int, when: int, vals: list[int]) -> dict[str, Any]:
    topic = next(k for k, v in EVENTS.items() if v["name"] == event and "pool_v2" in v["sources"])
    return {
        "address": POOL,
        "blockNumber": hex(block),
        "blockTimestamp": hex(when),
        "blockHash": f"0x{block:064x}",
        "logIndex": "0x0",
        "topics": [topic, *([f"0x{0:064x}"] * 2 if event == "Swap" else [])],
        "data": "0x" + "".join(f"{v:064x}" for v in vals),
    }


def test_capture_commits_to_sqlite_and_feeds_paper_report(tmp_path: Path) -> None:
    path = tmp_path / "state.sqlite"
    store = Store(path)
    store.initialize(99, "0x" + "0" * 64)
    store.db.execute("INSERT INTO pools VALUES (?, 'pool_v2', ?, ?, 100, '{}')", (POOL, WBNB, TOKEN))
    store.add_entity(POOL, "pool_v2", 100)
    store.db.execute("INSERT INTO research_launches VALUES (?,100)", (POOL,))
    (stream,) = store.db.execute("SELECT stream FROM entities WHERE address=?", (POOL,)).fetchone()
    store.db.commit()

    store.commit_range(stream, 100, "0x100", [pool_log("Sync", 100, 1000, [10**12, 10**12])], shadow_clock=(1000, 1001))
    store.commit_range(stream, 200, "0x200", [pool_log("Swap", 175, 1885, [100, 0, 0, 99])], shadow_clock=(1888, 1890))
    store.commit_range(stream, 203, "0x203", [], shadow_clock=(1904, 1905))
    store.db.close()

    resumed = Store(path)
    resumed.commit_range(
        stream, 400, "0x400", [pool_log("Sync", 400, 3704, [11 * 10**11, 9 * 10**11])], shadow_clock=(3704, 3705)
    )
    outcome = report(resumed.db, stake=10**8, gas=1000, tax_bps=100)
    assert outcome["estimated_round_trips"] == 1
    assert outcome["execution_verified"] is False
    assert outcome["funded_tokens_observed"] == 1


def test_archive_backfill_is_pending_not_positive() -> None:
    snapshots = [
        Snapshot(1888, 2000, 10**12, 10**12, 100),
        Snapshot(1904, 2005, 10**12, 10**12, 100),
        Snapshot(3704, 3705, 11 * 10**11, 9 * 10**11, 100),
    ]
    assert quotes(snapshots, TOKEN, 1000, 1001, 10**8, 1000, 100).pnl(allow_modeled=True) is None
