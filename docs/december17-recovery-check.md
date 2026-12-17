# December 17: three more empty claims refuted; local health reporting verified

The three boundary blocks were fixed before loading receipts: first, lower
middle and last of the ten zero-log protocol claims in collector #107's
SHA-validated archive on 2026-12-16. The scope is exactly the six logged
addresses per claim. Paired independent headers match each archived boundary;
complete receipts reconcile transaction identities and their encoded trie
matches the agreed receipt root.

| Block | Receipts | All logs | Watched logs missing from published capture |
| ---: | ---: | ---: | ---: |
| 139040375 | 111 | 946 | 8 |
| 139042375 | 78 | 437 | 15 |
| 139044875 | 68 | 996 | 2 |

These 25 logs are distinct from previous sampled omissions. They refute
these three zero-log range claims, not all ten claims; do not infer 25
tokens or extrapolate a rate. The raw packets are kept as lab evidence, not
published as production state. Scope check uses the existing
`audit_entity_canary.check` on the exact three archived claims.

The research health reporter also completed a read-only offline replay, using
the real 1,135,397-byte monitor-state response by immutable Git blob hash,
and the pinned collector #107 archive. It emitted three local report files,
identified 12 cycle errors and one session error, and reported continuity
false with one examined batch. The harness deliberately refuses to read a
different archive, forbids API writes, and restricts the ancestry walk to
this single verified batch. This tests the reporter end-to-end on that
fixture, not all archive history, remote publishing, or a production repair.

Reproduce the latter with `PYTHONPATH=src python experiments/audit_health_offline.py DIR OUT`.
DIR contains the same four inputs documented in
[collector-health-failure-boundary.md](collector-health-failure-boundary.md).
No provider writes, workflows, strategy evaluation or trading were used.
