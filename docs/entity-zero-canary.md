# Entity zero-claim spot check (research only)

From the same digest-pinned December 14 batch documented in
[batch-coverage-audit.md](batch-coverage-audit.md), sort structurally valid
zero-log entity claims by end block then stream, retaining the exact address
list in each journal row. Choose the first, middle and last sorted claim
before examining receipts. Sample only their ending blocks.

| Block | Scoped addresses | Complete receipts | All block logs | Logs in scope |
|---|---:|---:|---:|---:|
| 136204167 | 100 | 120 | 586 | 0 |
| 136209770 | 100 | 117 | 741 | 0 |
| 137169625 | 100 | 162 | 1099 | 0 |

The archived boundary hash matched two independent endpoints
(`bsc-dataseed.bnbchain.org` and `bsc-rpc.publicnode.com`) at each selected
block. The complete BNB dataseed receipts passed the structural and
[receipt trie](receipt-root-audit.md) checks. The same check found matching
logs when tested with a synthetic positive scope from an address known to
emit in the first block. Wrong hashes and duplicate addresses were rejected.

This supports **zero at the three individual boundaries only**, not zero
through the three ranges (6,250 blocks each), the other reported zero claims,
or any inference about live freshness or how much economic coverage exists.
An unavailable response stays unverified.

## Reproduce

Follow the dependency instructions in the receipt-root audit. From the
verified archived JSONL retain the zero-claim rows and write a JSON list
with `stream`, `from_block`, `to_block`, `boundary_hash`, and `addresses`.
For each sampled block, save public request responses as
`<number>-official-header.json`, `<number>-public-header.json`, and
`<number>-receipts.json` with the full JSON-RPC message under `rpc`
(with ID equal to the decimal block number). Use `eth_getBlockByNumber`
(two sources, no full transactions) and `eth_getBlockReceipts` (BNB dataseed).

```sh
PYTHONPATH=src python experiments/audit_entity_canary.py empty-claims.json snapshots
```

Nothing here writes a production cursor or submits an order.
