# Receipt root verification (research only)

This offline check rebuilds the [EIP-2718 receipt trie](https://eips.ethereum.org/EIPS/eip-2718)
and compares the resulting Keccak root with two matching block headers. It adds a
check for altered event payloads even if a feed preserves valid event indices,
addresses, and aggregate bloom. It uses the existing structural audit first.

On December 15, 2026, the existing offline observations authenticated 1,304 receipts
and 88 watched logs across **two disjoint samples**, not 13 globally consecutive
blocks:

| Inclusive blocks | Receipts | Watched logs | Local verification |
| --- | ---: | ---: | ---: |
| 138519371–138519380 | 1011 | 78 | 0.23 s |
| 139313072–139313074 | 293 | 10 | 0.09 s |

These are the same events previously counted, now checked against their
cryptographic commitment. In each slice, replacing one genuine log payload
without otherwise changing the saved observation passed the earlier structural
check but failed the receipt root comparison. A root authenticates the
consensus receipt fields against trusted headers. It does not independently
prove consensus finality, derive the canonical block hash from the header,
authenticate transaction hashes against a transaction trie, establish timing
or prove continuity outside the stated ranges. This check has no network access,
no cursor writes, and does not model orders or returns.

## Reproduce

Use Python 3.12+ with an isolated environment. Tested package versions:
`trie==3.1.0`, `rlp==4.1.0`, `eth-hash[pycryptodome]==0.7.1`.
Get the reference observations as in [the receipt audit](receipt-slice-audit.md).
Each file must contain both `header` and `independent_header` plus `receipts`.
Use a trusted predecessor hash, not a value supplied by the same receipt source:

```sh
PYTHONPATH=src python experiments/verify_receipts_root.py observations \
  --anchor-number 138519370 \
  --anchor-hash 0x2844285bc57ff55ac2a2b97fcfee826974db4111eef221dc120086f2663fb758 \
  --through-block 138519380 --contracts src/bsc_lifecycle/contracts.json
```
