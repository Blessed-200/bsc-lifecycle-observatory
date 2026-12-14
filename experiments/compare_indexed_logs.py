"""Compare a bounded SQD NDJSON response to independently audited block receipts."""
import argparse
import hashlib
import json
from pathlib import Path

from bsc_lifecycle.receipt_audit import ReceiptAuditError, reconcile_slice


def log_values(log, rpc):
    index = int(log["logIndex"], 16) if rpc else log["logIndex"]
    if type(index) is not int or index < 0:
        raise ReceiptAuditError("Invalid indexed log index")
    return (index, log["transactionHash"].lower(), log["address"].lower(),
            tuple(x.lower() for x in log["topics"]), log["data"].lower())


def compare(rows, observations, anchor_number, anchor_hash, watched):
    # The cursor anchor and headers are supplied by the caller, not by the index.
    trusted = [(o["header"], o["receipts"]) for o in observations]
    for i, o in enumerate(observations, anchor_number + 1):
        for field in ("number", "hash", "parentHash", "timestamp", "transactions"):
            if o["header"][field] != o["independent_header"][field]:
                raise ReceiptAuditError(f"Reference providers disagree at {i}: {field}")
    wanted = reconcile_slice(anchor_number, anchor_hash, trusted, watched)
    if len(rows) != len(observations):
        raise ReceiptAuditError("Indexed block count mismatch")
    expected = {}
    for item in wanted:
        expected.setdefault(item["blockHash"].lower(), []).append(log_values(item, True))
    counts = []
    omitted_log_arrays = 0
    for i, (row, (header, _)) in enumerate(zip(rows, trusted, strict=True), anchor_number + 1):
        key = header["hash"].lower()
        h = row["header"]
        if (key != h["hash"].lower() or header["parentHash"].lower() != h["parentHash"].lower()
                or int(header["timestamp"], 16) != h["timestamp"]
                or ("number" in h and h["number"] != i)):
            raise ReceiptAuditError(f"Indexed block identity mismatch at {i}")
        # SQD omitted the array on a reference-confirmed zero-match block.
        omitted_log_arrays += "logs" not in row
        if not isinstance(row.get("logs", []), list):
            raise ReceiptAuditError(f"Missing indexed log list at {i}")
        actual = [log_values(log, False) for log in row.get("logs", [])]
        ref = expected.get(key, [])
        if sorted(actual) != sorted(ref):
            raise ReceiptAuditError(f"Indexed log/payload mismatch at {i}: expected {len(ref)}, got {len(actual)}")
        counts.append(len(actual))
    return {"blocks": len(counts), "logs": sum(counts), "empty_blocks": counts.count(0),
            "omitted_log_arrays": omitted_log_arrays, "counts": dict(zip(range(anchor_number+1, anchor_number+1+len(counts)), counts, strict=True))}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ndjson", type=Path)
    p.add_argument("receipt_directory", type=Path)
    p.add_argument("--contracts", type=Path, required=True)
    p.add_argument("--anchor-number", type=int, required=True)
    p.add_argument("--anchor-hash", required=True)
    p.add_argument("--through", type=int, required=True)
    a = p.parse_args()
    if a.through <= a.anchor_number:
        p.error("through must follow anchor")
    raw = a.ndjson.read_bytes()
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    ref = [json.loads((a.receipt_directory / f"{n}.json").read_text())
           for n in range(a.anchor_number + 1, a.through + 1)]
    watched = set(json.loads(a.contracts.read_text())["contracts"].values())
    print(json.dumps(compare(rows, ref, a.anchor_number, a.anchor_hash, watched)
                     | {"response_sha256": hashlib.sha256(raw).hexdigest()}, indent=2))


if __name__ == "__main__":
    main()
