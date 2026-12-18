# Narrow lifecycle event prefilter (research only)
The serial full-receipt pilot fell behind the finalized tip. This offline experiment checks whether two fixed event families can avoid some full-receipt calls. It is not a replacement for collection of trades, transfers, taxes, liquidity history or unknown events. It does not solve provider access or throughput for the observatory.

Birth and transition topic names are declared explicitly in the script and resolved to exact (emitter, first topic) pairs using the protocol configuration. The block bloom can show that a pair is impossible; a hit requires receipts because the address and topic may come from different logs, or the bits may collide. Before counting skips we checked contiguous paired headers, every receipts root, agreement between the two block blooms and reproduction of the block bloom from committed receipt blooms. Exact events use topic position zero. This still depends on canonical header trust and the supplied scope being complete for the intended use.

| Independently anchored inclusive block range | Blocks | Full reference receipts | Address-only candidates | Combined lifecycle candidates | Verified birth / transition logs |
|---|---:|---:|---:|---:|---:|
| 138519371–138519380 | 10 | 1,011 | 10 | 5 | 0 / 0 |
| 139952459–139952470 | 12 | 762 | 7 | 4 | 2 / 2 |

The narrow filter had no missed events in these fixtures and would have skipped 13 of 22 receipt calls, versus five skipped by address-only filtering. Both paths would still need their two per-block headers. The historical range verifies no positives for these two families; only the recent range tests positive recall. These counterfactual call savings do not establish wall-clock capacity, sustained allowed rate, complete chain coverage or a strategy.

Reproduce using the isolated dependencies in [receipt root audit](receipt-root-audit.md). Use the retained or independently rebuilt observations; the reference is not bundled. A fresh recent capture is not expected to reproduce the fixed-fixture test counts.

```sh
PYTHONPATH=src python experiments/audit_lifecycle_bloom.py /tmp/bsc-fresh src/bsc_lifecycle/contracts.json
PYTHONPATH=src python experiments/audit_lifecycle_bloom.py observations src/bsc_lifecycle/contracts.json \
 --historic-anchor 138519370 --historic-anchor-hash 0x2844285bc57ff55ac2a2b97fcfee826974db4111eef221dc120086f2663fb758 \
 --historic-through 138519380
BSC_TEST_WITNESSES=/path/to/original/recent/witnesses BSC_TEST_CONTRACTS=src/bsc_lifecycle/contracts.json \
 PYTHONPATH=src:experiments python -m unittest discover -s experiments -p test_lifecycle_bloom.py -v
```

Four offline checks on the fixed recent witnesses passed. Single-source and same-value dual header bloom mutations were rejected, as was a malformed topic length. No state, wallet or transactions were changed.
