# Indexed log audit (research only)

A development-only [SQD Portal BNB Chain](https://sqd.dev/chains/binance/) query,
checked on December 14, returned ten previously anchored blocks and all 78
watched logs in 3.01 seconds for this single finalized historical request.
Full block hashes, predecessor hashes, timestamps, transaction hashes, log
indices, contract addresses, topics and payloads matched our prior independent
headers and complete receipts. There was one verified zero-match block
(138519378), represented by an omitted log array. A later request from the
research environment received HTTP 403; no attempt to bypass it was made.
This is evidence for historical cross-check feasibility, not a live feed SLA.
The original observations and newer results are separate from modeled execution.

## Reproduce

Save a successful response to a plain NDJSON file. Query the public development
endpoint `https://portal.sqd.dev/datasets/binance-mainnet/stream` with:
`type=evm, fromBlock=138519371, toBlock=138519380, includeAllBlocks=true`.
Select block hash, parentHash and timestamp and log transactionHash, logIndex,
address, topics and data, using `logs: [{"address": [/* six contracts */]}]`.
Read actual addresses from `src/bsc_lifecycle/contracts.json`. For each
reference block, save a JSON object with `header`, `independent_header` and
`receipts` (two block-header sources and a complete receipt list). See
[receipt-slice-audit.md](receipt-slice-audit.md).

```sh
PYTHONPATH=src python experiments/compare_indexed_logs.py historical.ndjson observations \
  --contracts src/bsc_lifecycle/contracts.json --anchor-number 138519370 \
  --anchor-hash 0x2844285bc57ff55ac2a2b97fcfee826974db4111eef221dc120086f2663fb758 \
  --through 138519380
```

Original response SHA-256:
`232b67f75455ced05984cbc302febaead702ddfd6243dfcbf79bfb5b0fed81d7`.
An omitted indexed logs array is accepted only when the full reference receipts
confirm zero matches. A missing block, a missing reference, null logs, any
duplicate or changed payload, or a different chain fails the comparison.
This tool never changes a cursor or relies on successful HTTP alone.
