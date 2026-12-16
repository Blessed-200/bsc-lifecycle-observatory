"""Reconcile predeclared archived zero claims with exact-scope receipt canaries."""
import argparse
import json
from pathlib import Path
import re
from time import perf_counter

from bsc_lifecycle.receipt_audit import ReceiptAuditError
from verify_receipts_root import verify
from bsc_lifecycle.receipt_audit import reconcile_block

BLOCKS = (136204167, 136209770, 137169625)
ADDRESS = re.compile(r"0x[0-9a-f]{40}")


def check(claim, packets):
    n = claim["to_block"]
    a, b, receipts = packets
    if any(int(h["number"], 16) != n or h["hash"] != claim["boundary_hash"]
           for h in (a, b)):
        raise ReceiptAuditError("Claimed boundary and independent headers disagree")
    watched = {addr.lower() for addr in claim["addresses"]}
    if len(watched) != len(claim["addresses"]) or not watched or not all(ADDRESS.fullmatch(addr) for addr in watched):
        raise ReceiptAuditError("Invalid or duplicate scope addresses")
    t = perf_counter()
    summary = verify([{"header": a, "independent_header": b, "receipts": receipts}],
                     n - 1, a["parentHash"], watched)
    hits = reconcile_block(a, receipts, watched)
    return {"verified_receipts": summary["receipts"], "total_logs": sum(len(r["logs"]) for r in receipts),
            "scope_addresses": len(watched), "matches": len(hits), "block_hash": a["hash"],
            "matched_identities": [[r["transactionHash"], r["logIndex"], r["address"]] for r in hits],
            "verification_seconds": round(perf_counter() - t, 4),
            "status": "refuted_at_boundary" if hits else "zero_verified_at_boundary_only"}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("empty_claims", type=Path)
    p.add_argument("snapshots", type=Path)
    a = p.parse_args()
    records = json.loads(a.empty_claims.read_bytes())
    out = {}
    for n in BLOCKS:
        subset = [r for r in records if r["to_block"] == n]
        if len(subset) != 1:
            raise ValueError(f"Expected one predeclared claim at {n}")
        c, = subset
        base = {"stream": c["stream"], "from": c["from_block"], "through": n}
        try:
            bundles = [json.loads((a.snapshots / f"{n}-{k}.json").read_text())["rpc"]
                       for k in ("official-header", "public-header", "receipts")]
            if any(z["id"] != n or z.get("error") for z in bundles):
                raise ValueError("RPC record mismatch")
            out[n] = base | check(c, [z["result"] for z in bundles])
        except (ValueError, KeyError, FileNotFoundError) as e:
            out[n] = base | {"status": "unverified", "reason": type(e).__name__ + ": " + str(e)}
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
