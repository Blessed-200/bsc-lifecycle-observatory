import json
from pathlib import Path
from typing import Any, cast

import pytest

from bsc_lifecycle import archive
from bsc_lifecycle.archive import Github, TransportError
from bsc_lifecycle.codec import EVENTS
from bsc_lifecycle.collector import Collector
from bsc_lifecycle.health import read_json
from bsc_lifecycle.network import Reader
from test_lifecycle import make_archive


class BigReport:
    repo = "owner/name"

    def __init__(self, payload: str) -> None:
        self.payload = payload
        self.commands: list[tuple[str, ...]] = []

    def api(self, path: str, *, missing_ok: bool = False) -> dict[str, Any]:
        assert path == "contents/monitor-state.json?ref=lifecycle-reports"
        assert not missing_ok
        return {"type": "file", "encoding": "none", "content": "", "sha": "a" * 40}

    def command(self, *args: str) -> str:
        self.commands.append(args)
        return self.payload


def test_large_report_reads_raw_immutable_blob() -> None:
    payload = {"schema": 1, "data": "x" * 1_050_000}
    transport = BigReport(json.dumps(payload))
    got = read_json(cast(Github, transport), "monitor-state.json", "lifecycle-reports")
    assert got == payload
    assert transport.commands == [
        ("api", "-H", "Accept: application/vnd.github.raw+json", "repos/owner/name/git/blobs/" + "a" * 40)
    ]


def test_large_report_malformed_json_fails() -> None:
    with pytest.raises(TransportError, match="malformed report JSON"):
        read_json(cast(Github, BigReport("<not JSON>")), "monitor-state.json", "lifecycle-reports")


def test_checkpoint_size_is_rejected_before_publish(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store, journal, transport = make_archive(tmp_path)
    monkeypatch.setattr(archive, "ARCHIVE_LIMIT_BYTES", 100)
    with pytest.raises(TransportError, match="uncompressed limit"):
        archive.publish(store, journal, tmp_path, cast(Github, transport), {})
    assert not transport.path.exists()
    assert list(tmp_path.glob("raw-*.jsonl"))


def test_only_recent_explicitly_migrated_pool_gets_extra_slots(tmp_path: Path) -> None:

    store, journal, _ = make_archive(tmp_path)
    token, pool, quote = ("0x" + i * 40 for i in "123")
    topic = next(topic for topic, event in EVENTS.items() if event["name"] == "LaunchedToDEX")
    store.db.execute("INSERT INTO pools VALUES (?, 'pool_v2', ?, ?, 124, '{}')", (pool, token, quote))
    store.add_entity(pool, "pool_v2", 124)
    reader = cast(Reader, object())
    collector = Collector(store, journal, reader, research_priority=True)
    assert collector.priority_streams(150, 151) == []
    store.apply(
        {
            "blockNumber": hex(125),
            "blockTimestamp": hex(1000),
            "blockHash": "0x" + "f" * 64,
            "logIndex": "0x0",
            "topics": [topic],
            "data": "0x" + token[2:].zfill(64) + pool[2:].zfill(64) + "0" * 128,
        },
        "flap_curve",
    )
    (stream,) = store.db.execute("SELECT stream FROM entities WHERE address=?", (pool,)).fetchone()
    assert collector.priority_streams(150, 151) == [stream]
    assert collector.priority_streams(150, 451) == []
    assert Collector(store, journal, reader).priority_streams(150, 151) == []
