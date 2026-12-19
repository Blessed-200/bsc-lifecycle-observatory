# Dec 19: finalized blocks advance; archival logs do not

Read-only audit of four published bundles from release `lifecycle-2026-12-19`. Every outer tarball matched its release SHA-256, and the raw tape and status matched the embedded hashes and sizes. No RPC request was made during this audit.

| Bundle hash prefix | Finalized head, last read | Range requests | PublicNode response |
|---|---:|---:|---|
| 41d2c7 | 140163240 | 12 | Four JSON-RPC 4444, pruned history unavailable |
| 7b9a38 | 140233158 | 12 | Four JSON-RPC 4444, pruned history unavailable |
| 33ca13 | 140295274 | 9 | One HTTP 403, archive token required |
| f00c4f | 140329521 | 9 | One HTTP 403, archive token required |

All 42 log requests were for blocks 139049876–139050375 and the same six-address filter. Besides the ten PublicNode errors, the official dataseed and Defibit each returned sixteen JSON-RPC -32005 limit errors, carried in HTTP 200 responses. None returned a result list, not even an empty one. The tapes show 16 successful finalized-head observations, 48 cycle failures, four failed sessions, and no completed cycle. The status in all four archives reported the same protocol cursor (139049875), oldest entity cursor (135599500), and observed tokens (52215). The gap from the last recorded finalized head to the protocol cursor was 1,279,646 blocks. These four bundles took 366,720,578 compressed bytes; publication size and finalized-head advancement are not evidence of new log coverage.

## Reproduce

Download the four assets from the Dec 19 release by matching the listed hash prefixes. Verify each complete tarball against the digest encoded in its asset name. Open only `manifest.json`, `status.json`, and `raw-*.jsonl`. Verify the raw tape and status against the manifest. For every raw entry with `request.method == "eth_getLogs"`, decode `body_b64` as JSON. Classify the inner error separately from the HTTP status. Compare range and address count from the request with the cursor values in `status.json`. For finalized-head observations filter `eth_getBlockByNumber` with first parameter `finalized`, then parse the returned block number as hexadecimal.

## Implications

The sample distinguishes availability of finalized headers from availability of archival logs. It does not establish that narrower queries work, that provider access constraints can be bypassed, or that the missing interval has zero events. Do not retry an explicitly denied request without a change in authorized access. Keep live observation and the historical gap separate in research; do not move the production cursor or infer a verified cohort. A future archival source should show explicit access to this interval and agree with an independently verified positive control before work resumes. No wallet, funds, orders, or production changes.
