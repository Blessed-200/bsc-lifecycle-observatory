"""Compare candidate-only BSC receipts against a fully checked reference, offline."""

import argparse
import hashlib
import json
from pathlib import Path

from bsc_lifecycle.bloom_audit import BlockObservation, audit_bloom_slice


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("--anchor-block", type=int, required=True)
    p.add_argument("--anchor-hash", required=True)
    p.add_argument("--through-block", type=int, required=True)
    p.add_argument("--check-all", action="store_true")
    args = p.parse_args()
    try:
        from Crypto.Hash import keccak  # noqa: PLC0415
    except ImportError:
        p.exit(1, "Install the separate research dependency pycryptodome==3.23.0\n")

    def digest(data: bytes) -> bytes:
        hashed: bytes = keccak.new(digest_bits=256, data=data).digest()
        return hashed

    config = Path(__file__).resolve().parents[1] / "src/bsc_lifecycle/contracts.json"
    watched = set(json.loads(config.read_bytes())["contracts"].values())
    rows = []
    timing = {}
    try:
        for n in range(args.anchor_block + 1, args.through_block + 1):
            row = json.loads((args.directory / f"{n}.json").read_bytes())
            rows.append(BlockObservation(row["header"], row["independent_header"], row.get("receipts")))
            timing[n] = row.get("observed", {})
        a = audit_bloom_slice(
            args.anchor_block,
            args.anchor_hash,
            args.through_block,
            rows,
            watched,
            digest,
            check_all_receipts=args.check_all,
        )
    except (OSError, KeyError, TypeError, ValueError) as exc:
        p.exit(1, f"Slice not verified: {exc}\n")
    ids = hashlib.sha256()
    for log in a.logs:
        v = [log[key].lower() for key in ("address", "blockHash", "transactionHash", "logIndex")]
        ids.update(json.dumps(v, separators=(",", ":")).encode() + b"\n")

    def cost(parts: list[tuple[int, str]]) -> dict[str, int | float]:
        measures = [timing[n].get(k) for n, k in parts]
        usable = [v for v in measures if v is not None]
        return {
            "measured": len(usable),
            "requests": len(parts),
            "bytes": sum(v[0] for v in usable),
            "summed_rpc_seconds": round(sum(v[1] for v in usable), 3),
        }

    common = [(n, k) for n in timing for k in ("header", "independent_header")]
    print(
        json.dumps(
            {
                "verified_against_all_receipts": args.check_all,
                "blocks": a.checked,
                "negative": a.negatives,
                "candidates": a.candidates,
                "false_positives": a.false_positives,
                "watched_logs": len(a.logs),
                "event_identity_digest": ids.hexdigest(),
                "candidate_path": cost(common + [(n, "receipts") for n in a.candidates]),
                "all_receipts_path": cost(common + [(n, "receipts") for n in timing]),
                "one_header_all_receipts": cost([(n, k) for n in timing for k in ("header", "receipts")]),
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
