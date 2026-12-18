# Same-transaction lifecycle and execution clock audit
Replayed the original 12 consecutive recent blocks 139952459–139952470 from the Dec 17 pilot, not a new or complete cohort. After paired headers and 762 receipts were reconciled with 12 committed roots, the decoder classified 39 of 52 watched-emitter logs, with 13 retained as UNKNOWN. Four buys and three sells occurred in seven transactions across six token addresses. Amounts were not priced or treated as fills.

Both explicit births had a Pancake V2 factory PairCreated log for the exact token in the **same transaction**, before TokenCreated. Both transactions also logged a curve buy shortly after TokenCreated in log index order. That ordering does not mean a later observer could enter between those events: they occurred within one transaction. The witnessed receipt/header delivery for the two blocks was 30.23 and 36.39 seconds after their block timestamps, before any remaining processing or order latency. The observed pairs emitted no Sync in those creation transactions and there was no explicit migration event for either birth in the verified cut. PairCreated alone does not prove liquid reserves, exit capacity, or migration; absence of Sync in those two receipts is not a claim about pool state beyond them. There were zero later curve trades for the two births within these blocks; downstream prices/exits remain censored.

The practical filter for future replay is to require an independent liquidity witness, actual observation time, and a strictly subsequent executable opportunity. Do not count buys inside the creation transaction as an attainable entry or label missing exits as zero cost. No wallet or execution.

Run locally using the earlier recent receipt fixture and dependencies documented in [the receipt pilot](recent-finalized-receipts.md):
```sh
PYTHONPATH=src python experiments/audit_lifecycle_edges.py /path/to/original/witnesses
BSC_TEST_WITNESSES=/path/to/original/witnesses PYTHONPATH=src:experiments \
  python -m unittest discover -s experiments -p test_lifecycle_edges.py -v
```
Four controls passed on the original witness. The [PancakeSwap event declarations](https://github.com/pancakeswap/pancake-v2-subgraph/blob/master/subgraph.yaml) distinguish factory PairCreated and pair Sync; the pinned repository configuration binds the emitters and event topics used for decoding here.
