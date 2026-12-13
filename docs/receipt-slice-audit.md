# Receipt slice audit (research only)

The collector previously recorded an empty protocol range after a successful RPC response.
This tool checks a bounded historical slice with headers from one source and complete
block receipts from another. It does not ingest logs, rewind cursors, place orders,
or prove that a historical event was seen live.

## Reproduce the December 13, 2026 sample

For blocks 138519371–138519385, save one `<block>.json` per block with keys
`header` (the JSON-RPC result of `eth_getBlockByNumber`, full transactions false at
`https://bsc-rpc.publicnode.com`) and `receipts` (the result of
`eth_getBlockReceipts` at `https://bsc-dataseed.bnbchain.org`). Both methods take the
hex block number. Use individual, paced requests and bounded retries; stop on rate
limits rather than bypassing them. An unsuccessful response is not an empty block.
If collecting for onward research, record the observation timestamp separately
from the header timestamp. Pass only data files, not their surrounding JSON-RPC envelope.

```sh
PYTHONPATH=src python experiments/audit_receipt_slice.py ./observations \
  --anchor-block 138519370 \
  --anchor-hash 0x2844285bc57ff55ac2a2b97fcfee826974db4111eef221dc120086f2663fb758 \
  --through-block 138519385
```

Observed: 15 contiguous blocks, 1,438 receipts, 123 logs matching the six
configured protocol contracts across 13 blocks. The previous capture reported
zero protocol logs in its encompassing range. The first already reported canary
(4 logs, block 138519375) is included in these 123; don't add its count again.
Final block hash: `0xcce96825417527f6efa7f2bfa4c9d216bbdb3a577b7786961fe5bd8a93febd8c`.
Event identity digest: `642304ea8a586db9ad1978b4b8a4a5147bf966c05bd38961ddc79c4f7d2c3cc8`.
The paced serial sample took about 75 seconds, much too slow to recommend as
the primary live collector. Do not extrapolate the sample to unsampled blocks.

The checker compares header continuity from the pinned predecessor, covers the
exact header transaction list, validates receipt/log identities and global log
ordering, and reconciles cumulative gas and the aggregate receipt log bloom
against each header. It does not recompute the receipts trie or independently
authenticate the header chain. In particular it cannot certify a truncated log
sequence that still passes the structural checks and whose bloom isn't independently
recomputed. This result is not continuous cohort coverage or strategy validation.
