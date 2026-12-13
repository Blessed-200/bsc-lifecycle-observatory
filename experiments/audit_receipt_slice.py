"""Read local JSON observations and print a summary without touching state."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from bsc_lifecycle.receipt_audit import reconcile_slice


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path, help="one <block>.json per observation")
    p.add_argument("--anchor-block", type=int, required=True)
    p.add_argument("--anchor-hash", required=True)
    p.add_argument("--through-block", type=int, required=True)
    args = p.parse_args()
    configs = Path(__file__).resolve().parents[1] / "src/bsc_lifecycle/contracts.json"
    watched = set(json.loads(configs.read_bytes())["contracts"].values())

    observations = []
    counts: Counter[int] = Counter()
    input_hash = hashlib.sha256()
    try:
        for n in range(args.anchor_block + 1, args.through_block + 1):
            body = (args.directory / f"{n}.json").read_bytes()
            input_hash.update(hashlib.sha256(body).digest())
            row = json.loads(body)
            observations.append((row["header"], row["receipts"]))
            counts[n] = len(row["header"]["transactions"])
        matches = reconcile_slice(args.anchor_block, args.anchor_hash, observations, watched)
    except (OSError, TypeError, KeyError, ValueError) as exc:
        p.exit(1, f"Slice not verified: {exc}\n")
    counts_by_block = Counter(int(log["blockNumber"], 16) for log in matches)
    event_hash = hashlib.sha256()
    for log in matches:
        identity = [log[key].lower() for key in ("address", "blockHash", "transactionHash", "logIndex")]
        event_hash.update(json.dumps(identity, separators=(",", ":")).encode() + b"\n")
    print(
        json.dumps(
            {
                "status": "STRUCTURALLY_RECONCILED_NOT_TRIE_VERIFIED",
                "anchor_hash": args.anchor_hash,
                "first_block": args.anchor_block + 1,
                "last_block": args.through_block,
                "last_block_hash": observations[-1][0]["hash"],
                "blocks": len(observations),
                "receipts": sum(counts.values()),
                "watched_logs": len(matches),
                "positive_blocks": dict(counts_by_block),
                "input_digest": input_hash.hexdigest(),
                "event_identity_digest": event_hash.hexdigest(),
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
