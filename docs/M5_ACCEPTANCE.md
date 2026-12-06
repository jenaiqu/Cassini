# M5 implementation checkpoint

Started at clean local main `0a962c8`. The full baseline suite passed 704 tests in 18.92s. The resulting foreground mission implementation passed **712 tests in 19.60s**. Ruff, both size checks, compilation, existing synthetic evaluation and the disposable terminal demonstration passed. Original tests, specs, frozen contracts and the architect-owned security modules match the baseline.

| Area | Checkpoint and verified scope |
| --- | --- |
| A–C | `935f3a1` and `ea04e09` add versioned mission/grant data and objective dependencies with deterministic cycle and project checks. Grant renewal records immutable IDs and the prior grant. A 30-day default and explicit shorter duration are tested. |
| D–F | `ea04e09` adopts validated in-scope M4 plans and records operator-directed plan revisions. Project scope, qualified research entries and exact knowledge revisions are persisted. |
| G–H | `935f3a1` and `ea04e09` persist checkpoints, cancel pending work and reconcile through M4. One foreground advance chooses one approved ready child. No concurrent in-flight job per mission and one new admission per UTC-second bucket are enforced. The graph capacity is a separate interactive storage/work bound. Grants have no default action-count cap. |
| I | `ea04e09` provides CLI inspection and terminal confirmation. The real CLI rejected a piped answer in a process without a terminal, accepted the displayed one-time challenge on a private synthetic terminal and then verified a 42 result. |
| J | Final integration records regressions, benchmark measurements and remaining scope. The full extended milestone remains open. |

The end-to-end service fixture observed a blocked dependent step, verified multiplication, saved scoped uncertainty with provenance, checkpointed, reopened and verified an evidence step. Another scenario expired a grant, renewed explicitly, recorded a plan revision and cancelled the objective. Two tests revoked authority just before M4 claim or after claim and before transactional completion. Audit failure rolled back admission, linkage and receipt. Copying the mission database preserved SQLite integrity but invalidated standing grants because file identity changed. M5 schema 1 upgrades transactionally to 2. Conversations, Knowledge Web and usage retain their separate ownership and existing versions.

## Remaining milestone work

The generator decomposes a fixed approved operation scope or adopts a validated M4 draft. Autonomous discovery of novel objectives from changing research state, evidence-driven automatic replanning, project-level decision history and richer research lifecycle evaluation still need implementation and acceptance. Recovery tests exercise restart and copied file identity but do not cover all requested process-death points for individual M5 transactions. Production operation coverage is limited to arithmetic and scoped reads. Workstation Windows ACL/restore and real 6B-or-larger model evaluation remain unverified. Benchmark coverage is small-graph and does not establish scaling at the graph limit.

[CLI and operator workflow](M5_OPERATIONS.md) · [Measured performance](M5_PERFORMANCE.md) · [Milestone boundary](M5_M6_BOUNDARY.md)

M5 PARTIALLY COMPLETED — REMAINING WORK DOCUMENTED
