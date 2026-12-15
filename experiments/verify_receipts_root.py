"""Offline proof that a bounded receipt snapshot matches two trusted headers."""
import argparse
import json
from pathlib import Path

import rlp
from trie import HexaryTrie

from bsc_lifecycle.receipt_audit import ReceiptAuditError, _field, _quantity, reconcile_slice


def raw(value, label, size=None):
    return bytes.fromhex(_field(value, label, size)[2:])


def encode_receipt(receipt):
    kind = _quantity(receipt.get("type"), "receipt type")
    status = _quantity(receipt.get("status"), "receipt status")
    if not 0 <= kind < 128 or status not in (0, 1):
        raise ReceiptAuditError("Unsupported receipt encoding")
    logs = [
        [raw(log["address"], "address", 20),
         [raw(t, "topic", 32) for t in log["topics"]], raw(log["data"], "log data")]
        for log in receipt["logs"]
    ]
    body = rlp.encode([
        status, _quantity(receipt["cumulativeGasUsed"], "cumulative gas"),
        raw(receipt["logsBloom"], "receipt bloom", 256), logs,
    ])
    return bytes([kind]) + body if kind else body


def receipt_root(receipts):
    trie = HexaryTrie({})
    for receipt in receipts:
        index = _quantity(receipt["transactionIndex"], "transaction index")
        key = rlp.encode(index)
        if trie.exists(key):
            raise ReceiptAuditError(f"Duplicate receipt index: {index}")
        trie[key] = encode_receipt(receipt)
    return trie.root_hash


def verify(observations, anchor, parent_hash, watched):
    packets = [(o["header"], o["receipts"]) for o in observations]
    selected = reconcile_slice(anchor, parent_hash, packets, watched)
    types = set()
    for n, o in enumerate(observations, anchor + 1):
        a, b = o["header"], o["independent_header"]
        for name in ("number", "hash", "parentHash", "timestamp", "transactions", "receiptsRoot"):
            if a[name] != b[name]:
                raise ReceiptAuditError(f"Independent header mismatch: {name} at {n}")
        if receipt_root(o["receipts"]) != raw(a["receiptsRoot"], "receipts root", 32):
            raise ReceiptAuditError(f"Receipt data does not match committed root at {n}")
        types.update(int(r["type"], 16) for r in o["receipts"])
    return {"blocks": len(observations), "receipts": sum(len(r) for _, r in packets),
            "watched_logs": len(selected), "receipt_types": sorted(types)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    parser.add_argument("--anchor-number", required=True, type=int)
    parser.add_argument("--anchor-hash", required=True)
    parser.add_argument("--through-block", required=True, type=int)
    parser.add_argument("--contracts", required=True, type=Path)
    args = parser.parse_args()
    if args.through_block <= args.anchor_number:
        parser.error("through-block must follow anchor-number")
    cases = [json.loads((args.observations / f"{n}.json").read_text())
             for n in range(args.anchor_number + 1, args.through_block + 1)]
    watched = set(json.loads(args.contracts.read_text())["contracts"].values())
    print(json.dumps(verify(cases, args.anchor_number, args.anchor_hash, watched)))


if __name__ == "__main__":
    main()
