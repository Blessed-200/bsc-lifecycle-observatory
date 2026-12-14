"""Capture a bounded batch of paired public BSC block headers, without writing collector state."""

import argparse
import json
import time
import urllib.request
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from bsc_lifecycle.bloom_audit import parse_header_batch

PUBLICNODE = "https://bsc-rpc.publicnode.com"
DATASEED = "https://bsc-dataseed.bnbchain.org"


def request(host: str, numbers: Sequence[int]) -> tuple[dict[int, dict[str, Any]], dict[str, int | float]]:
    if host not in {PUBLICNODE, DATASEED}:
        raise ValueError("Unexpected source")
    body = json.dumps(
        [{"jsonrpc": "2.0", "id": n, "method": "eth_getBlockByNumber", "params": [hex(n), False]} for n in numbers]
    ).encode()
    req = urllib.request.Request(host, data=body, headers={"Content-Type": "application/json"})  # noqa: S310
    started = time.monotonic()
    with urllib.request.urlopen(req, timeout=18) as response:  # noqa: S310
        limit = 2_000_000
        data = response.read(limit + 1)
        if len(data) > limit:
            raise ValueError("Response exceeds the research sample limit")
    return parse_header_batch(json.loads(data), numbers), {
        "batch_rows": len(numbers),
        "bytes": len(data),
        "rpc_seconds": time.monotonic() - started,
        "received_at": time.time(),
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("--first-block", type=int, required=True)
    p.add_argument("--last-block", type=int, required=True)
    a = p.parse_args()
    if a.first_block < 1 or not 1 <= a.last_block - a.first_block + 1 <= 8:
        p.error("Request between one and eight adjacent positive block heights")
    blocks = tuple(range(a.first_block, a.last_block + 1))
    try:
        a.directory.mkdir(parents=True, exist_ok=True)
        if any((a.directory / f"{n}.json").exists() for n in blocks):
            raise ValueError("Refusing to overwrite existing observations")
        timings = []
        for i in range(0, len(blocks), 4):
            group = blocks[i : i + 4]
            one, t1 = request(PUBLICNODE, group)
            two, t2 = request(DATASEED, group)
            timings.append({"blocks": group, "primary": t1, "secondary": t2})
            for n in group:
                with (a.directory / f"{n}.json").open("x") as out:
                    json.dump({"header": one[n], "independent_header": two[n]}, out)
        with (a.directory / "header_batch_observations.json").open("x") as f:
            json.dump(timings, f, indent=2)
    except (OSError, ValueError) as exc:
        p.exit(1, f"Batch not completed: {exc}\n")
    print(json.dumps(timings))


if __name__ == "__main__":
    main()
