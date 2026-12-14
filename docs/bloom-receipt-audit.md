# Paired-header address prefilter (research only)

A BSC block's log bloom can rule out a watched contract, conditional on a correct
canonical header. A hit only means the block may contain an event. Reconcile full
receipts for every candidate. Require matching header commitments, transaction
hashes and parent links against an externally pinned predecessor. Neither agreeing
RPC responses nor the receipt audit re-derive the canonical chain or the receipts
trie. Do not use this experiment to re-label historical coverage, move collection
cursors, or treat recovered events as live observations.

For the address bits, see [BSC's bloom implementation](https://github.com/bnb-chain/bsc/blob/master/core/types/bloom9.go).
Ethereum Keccak-256, not standard SHA3-256, is required. The optional CLI uses
PyCryptodome; the production install and collector are unchanged.

## Reproduce and verify the control

Use the historical December 13 span and pin described in
[Receipt slice audit](receipt-slice-audit.md). For each block, save
`<block>.json` containing these JSON-RPC results and optional request timing:

* `header`: PublicNode `eth_getBlockByNumber`, full transactions false.
* `independent_header`: BNB Chain dataseed, same method and arguments.
* `receipts`: BNB Chain dataseed `eth_getBlockReceipts`. Include every block
  for the control, including bloom negatives.
* `observed`: optional dictionary keyed by those three fields, with values
  `[response_bytes, rpc_seconds, received_at_unix_seconds]`. RPC seconds are
  added, not presented as worker-pool wall time.

Use paced read-only requests with bounded timeouts. Do not interpret missing
responses, errors or a provider mismatch as empty blocks. Using the verified
historical endpoints, request limits and current method support are documented
by [BNB Chain](https://docs.bnbchain.org/bnb-smart-chain/developers/json_rpc/json-rpc-endpoint/).

```sh
python -m pip install pycryptodome==3.23.0  # isolated research environment
PYTHONPATH=src python experiments/audit_bloom_slice.py ./observations \
  --anchor-block 138519370 \
  --anchor-hash 0x2844285bc57ff55ac2a2b97fcfee826974db4111eef221dc120086f2663fb758 \
  --through-block 138519385 --check-all
```

Without `--check-all`, omit receipts for negative blocks; positive candidates
still require receipts. Two sources with matching bad blooms are not independent
cryptographic proof. This component is an audit experiment, not a replacement
for an indexed, independently verifiable ingestion source.

## Header batch transport

A separate read-only CLI fetches at most eight adjacent headers, in groups of at
most four per host, with no retries. It rejects missing, duplicate, mismatched
and errored response IDs. It saves response time and receipt clock per batch,
and refuses to overwrite prior block files. This only prepares observations;
the continuity and receipt checks are separate.

```sh
PYTHONPATH=src python experiments/capture_bloom_headers.py ./headers \
  --first-block 138519386 --last-block 138519393
```

The eight historical blocks extended the previously checked header chain from
138519385. Both services agreed on the eight full header profiles and
the end hash was
`0x694a2de5fa1bd061fa4a740f302e5a7cffd886c6e1b52cddfa7935e4601cb738`.
This extension had no receipts; all eight were bloom candidates, and none
may be labeled covered. Four sequential HTTP requests cost 35.6 summed RPC
seconds. A two-receipt batch on BNB Chain dataseed for 138519371–372 returned
exactly the same two receipt lists as individual calls (0.84 MB; 10.7 s vs
18.5 summed seconds individually). These are small canaries, not throughput
guarantees or evidence that larger responses will be supported.

## Recent finalized sample

Head observed around 14:23 UTC was 139313074. Independently matched headers
and official receipts for the preceding three finalized blocks, 139313072–074,
using 139313071 as the observed predecessor. The three had 293 receipts and
10 watched logs. The address bloom selected all three, one of them falsely
positive; nothing could be skipped. Direct receipt arrival was about 128,
152 and 176 seconds after the respective block times, including setup and
serial requests. This was a current-data check, not reliable live reception.
The historical production cursor noted in the same run was 139028375
(about 35.6 hours behind this sample), and continuity was not verified.

## Historical prefilter benchmark

Completed dual-source observations for 138519371–380 (the last five sample
blocks were not included in this run). The bloom selected all ten blocks,
one falsely positive (138519378). Full receipts confirmed 78 watched logs.
Against equally cross-checked full receipts, the prefilter saved zero receipt
calls. Paired verification used 30 calls and 257.4 summed RPC seconds; the
original one-header-plus-receipts cost comparison used 20 calls and 175.2
summed seconds. The event identity digest for these ten blocks is
`19fb0994bc8b1c9b7d7a298dfcb7f564082d51783742abef6bd8c828e451d0a4`.
Use `--through-block 138519380` for this specific comparison. The earlier
full-receipt result for 15 blocks remains separate.
