# M5 acceptance

Started at clean local main `0a962c8`. The full baseline suite passed 704 tests in 18.92s. The resulting foreground mission implementation passed **712 tests in 19.60s**. Ruff, both size checks, compilation, existing synthetic evaluation and the disposable terminal demonstration passed. Original tests, specs, frozen contracts and the architect-owned security modules match the baseline.

| Area | Checkpoint and verified scope |
| --- | --- |
| A–C | `935f3a1` and `ea04e09` add versioned mission/grant data and objective dependencies with deterministic cycle and project checks. Grant renewal records immutable IDs and the prior grant. A 30-day default and explicit shorter duration are tested. |
| D–F | `ea04e09` adopts validated in-scope M4 plans and records operator-directed plan revisions. Project scope, qualified research entries and exact knowledge revisions are persisted. |
| G–H | `935f3a1` and `ea04e09` persist checkpoints, cancel pending work and reconcile through M4. One foreground advance chooses one approved ready child. No concurrent in-flight job per mission and one new admission per UTC-second bucket are enforced. The graph capacity is a separate interactive storage/work bound. Grants have no default action-count cap. |
| I | `ea04e09` provides CLI inspection and terminal confirmation. The real CLI rejected a piped answer in a process without a terminal, accepted the displayed one-time challenge on a private synthetic terminal and then verified a 42 result. |
| J | Final integration records regressions, benchmark measurements and remaining scope. The completion verification follows below. |

The end-to-end service fixture observed a blocked dependent step, verified multiplication, saved scoped uncertainty with provenance, checkpointed, reopened and verified an evidence step. Another scenario expired a grant, renewed explicitly, recorded a plan revision and cancelled the objective. Two tests revoked authority just before M4 claim or after claim and before transactional completion. Audit failure rolled back admission, linkage and receipt. Copying the mission database preserved SQLite integrity but invalidated standing grants because file identity changed. M5 schema 1 upgrades transactionally to 2. Conversations, Knowledge Web and usage retain their separate ownership and existing versions.

## Completion from 4c8b8ef

Checkpoint `2889f8d` completes the local foreground scope across packages A–J. Discovery found a current unresolved claim and a separate retained research gap while ignoring an unapproved project. Concurrent requests shared one objective. Adaptive checks repaired changed evidence, observed a prerequisite become satisfied, and revised after a confirmed no-effect attempt. Completed receipts remained intact. Uncertain work required reconciliation.

A terminated subprocess left a queued job with zero attempts. Reopening rejected the expired grant. Fresh owner renewal and a new evidence revision allowed repair and verified execution via M4. Faults during extension initialization, discovery and repair rolled back atomically. A counted synthetic provider proposed unapproved operands, leaving zero executable jobs.

A disposable controlling terminal confirmed a real project decision, and a redirected process without a terminal could not approve it. Competing confirmations produced one successor. History retained the original source and rationale. CLI discovery and adaptive advancement completed through M4. The benchmark exercised graphs of 10, 100 and 256 objectives.

**726 passed in 21.46s.** Ruff, both size checks, compilation, CLI smoke and six synthetic model-evaluation cases passed. Existing tests, specs, frozen contracts and architect-owned permission and spend code match the baseline. The additive extension stays in conversations.db with independent version metadata.

Windows ACL and restore acceptance and live 6B-or-larger model testing remain pending. Synthetic planning establishes integration and authorization properties. M6 remains separately commissioned.

[Operations](M5_OPERATIONS.md) · [Performance](M5_PERFORMANCE.md) · [M5/M6 boundary](M5_M6_BOUNDARY.md)

M5 PERSISTENT INTELLIGENCE ACCEPTED WITH DOCUMENTED LIMITATIONS
