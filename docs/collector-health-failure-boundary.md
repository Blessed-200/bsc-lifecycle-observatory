# Collector and health reporter failed independently: 16 December 2026

Evidence from the public Actions logs and archived data, read-only. Neither
workflow was modified or re-run. This is not a coverage or strategy verdict.

- [Collector #107](https://github.com/Blessed-200/bsc-lifecycle-observatory/actions/runs/49906385227)
  failed with “sources unavailable for 12 cycles; data retained”. It published
  a partial archive first: `lifecycle-2026-12-16`, SHA-256
  `c78fd0786a9a93b28baf9ed09a0d5c51798b5f1739ef9ff3701c2c16c5a3d8b0`.
  The cursor advanced 139039875→139044875 with zero completed cycles and no
  entity cursor movement. The SHA-verified journal contains ten protocol
  eth_getLogs responses returning empty arrays and twelve JSON-RPC errors on
  other eth_getLogs calls (four PublicNode pruned-history errors, eight
  limit errors across two other hosts). HTTP 200 is common to both cases.
  The journal asserts ten contiguous empty ranges. These are not independently
  verified empties or proof of continuity.
- [Health report #70](https://github.com/Blessed-200/bsc-lifecycle-observatory/actions/runs/49865861779)
  exited in about a second at `read_json`, before walking archives.
  The public Contents response for `lifecycle-reports/monitor-state.json` has
  size 1,135,397 bytes, encoding `none`, and no inline body. Its immutable
  blob `5f2e09c4f064349e7edb24479ce204e01c12a509` returns valid schema-1 JSON
  with the raw media type, and the byte count and Git blob hash match.
  With these exact captured responses, the reader from the production run
  (ec7c2de) rejects the contents response; the existing research reader
  (cf0b9f7) loads it using the immutable blob. A same-length mutation fails
  identity verification. This verifies the failed read boundary, not a whole
  report run, publication permission, provider repair, or production change.

Reproduce with `python experiments/audit_failure_boundary.py DIR`. In DIR,
place the pinned `state.json` pointer, matching release archive as
`batch.tar.gz`, the public Contents metadata as `monitor-meta.json`, and the
raw immutable Git Blobs API response as `monitor-blob-response.json`.
No credentials, writes to state, or real trading are needed. Do not replace
the pinned pointer with the current moving tip to reproduce this run.
