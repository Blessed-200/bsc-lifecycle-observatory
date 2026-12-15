# Coverage claims versus missing evidence (research only)

This read-only census verifies an archive against the pinned pointer's SHA-256,
checks the embedded manifest and SQLite integrity, and partitions inclusive
block ranges per stream. The database cursor is an upper bound for accepting a
journal claim, not itself evidence of coverage. A journal claim of zero logs is
not a cryptographically verified absence. A nonempty range says there were logs
somewhere in that interval, not at every block. Overlapping claims are counted
once, and incompatible classifications remain separate.

```sh
PYTHONPATH=src python experiments/audit_batch_coverage.py batch.tar.gz \
  --expected-sha256 4cec1e95695726196bf559f276a4fb6e1212bab617b5f96295e03ad82e4e9afc
```

## Archived batch examined on December 15

- Published pointer: asset from release `lifecycle-2026-12-14`, SHA above.
  64 structurally valid range claims: 40 zero-log and 24 nonempty, with
  none uncommitted or invalid under the checked metadata.
- Protocol: the previous cursor is 139020875. The journal claims exactly
  139020876–139028375 (7,500 blocks). Earlier blocks were **not evidenced
  by this batch**, not necessarily missing from its predecessors.
- Entities: 852 streams contain 85,183 entity records (52,215 tokens,
  32,530 v2 pools, 438 v3 pools); only 48 streams have a range claim in this
  batch. Claims cover 250,000 zero-log and 6,966 nonempty stream-block pairs.
  A single chain block can appear in multiple streams; counts cannot be
  added across streams to get unique blocks. Journal ranges describe the
  addresses monitored at the time, not every token in a stream since birth.
- The result does not independently establish live continuity, the quality
  of zero-log claims, first-24h completeness, or executability. The next step
  is to link parent manifests and target selected zero-log ranges for an
  independent comparison against full receipts, not to reset production.
