# Read-only BSC finalized receipt pilot, 2026-12-17
At 22:22–22:23 UTC the official BNB Chain dataseed served complete recent receipts. PublicNode was used only as a separate header cross-check, not as a log source. Three capped sequential cycles started below the slower reported finalized tip, validated every parent link, reconciled each receipt with the header transaction list and recomputed each committed receipts root. All 12 blocks (139952459–139952470) verified: 762 receipts and 52 logs emitted by the six watched protocol addresses (not 52 trades or tokens). The anchor was 139952458. Only those blocks are proven, not the gap to production.

| Cycle | Through | Slower finalized tip sampled before cycle | Watched logs |
|---|---:|---:|---:|
| 0 | 139952462 | 139952462 | 8 |
| 1 | 139952466 | 139952499 | 28 |
| 2 | 139952470 | 139952537 | 16 |

The last response arrived 9.53–42.66 seconds after its block timestamp, before offline replay. At the last cycle's starting tip the captured prefix already lagged 67 blocks. This verifies a bounded live sample but falsifies sustained catch-up for this serial recipe under these observed conditions. No claim about future provider availability, sustained allowed request rates, trading economics or readiness. No production cursor, report, workflow, wallet or transaction was changed.

Reproduce from the repository root with Python, `rlp==4.1.0` and `trie==3.1.0` in an isolated environment. Use a fresh local output directory so witnesses are not overwritten:
```sh
PYTHONPATH=src python experiments/capture_finalized_receipts.py /tmp/bsc-fresh src/bsc_lifecycle/contracts.json
PYTHONPATH=src python experiments/replay_finalized_receipts.py /tmp/bsc-fresh src/bsc_lifecycle/contracts.json
BSC_TEST_WITNESSES=/tmp/bsc-fresh BSC_TEST_CONTRACTS=src/bsc_lifecycle/contracts.json \
  PYTHONPATH=src:experiments python -m unittest discover -s experiments -p test_recent_receipts.py -v
```
The original evidence was retained in the lab only. A new run samples new blocks; the positive-log control requires actual matching activity, and the finalized-head mutation targets the slower observed endpoint. Five controls on the original witnesses passed. For another approach, prioritize a bounded, independently checked address-indexed source or compare a fixed historical overlap using small verified batches instead of escalating public live request rates.
