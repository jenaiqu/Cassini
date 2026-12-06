# M5 implementation plan

Begin only on a later implementation assignment. Deliver the local foreground system first. Package gates use disposable SQLite stores and controlled providers. Existing contracts and original tests remain the baseline.

| Package | Dependencies | Deliverable and gate |
| --- | --- | --- |
| A · Mission and grants | M4 | Versioned immutable IDs and revisions. Owner issuance, exact scope, expiry and epoch. Prove no authority from a draft or stale grant. |
| B · Objectives | A | Persistent lineage, explicit metrics and bounded CRUD/status views. Prove revision CAS and restart continuity. |
| C · Dependencies | B | Typed edges, prerequisites and bounded cycle detection. Race concurrent inserts and reject cross-scope references. |
| D · Adaptive planning | C | Reuse draft parsing and staging. Link revisions to evidence and outcomes. Reject invalid plans and stale dependent bindings before dispatch. |
| E · Projects | B | Stable project mapping, decision history and milestones by immutable references. Verify label changes preserve scope. |
| F · Research state | C,E | Local question/evidence/hypothesis records and deterministic priorities. Preserve conflicting findings and unknowns. |
| G · Recovery | D,F | Versioned checkpoints with linked operation receipts, cancellation and reconciliation. Inject interruptions around SQLite commits. |
| H · Controlled foreground integration | A–G | Demonstrate one bounded local mission using arithmetic and scoped evidence. Apply current grants and M4 broker at admission and claim. Preserve scratch ASK. |
| I · CLI and evaluation | G,H | Scoped pages for missions through receipts and safe explainability. Measure actual calls and SQL statements. |
| J · Acceptance | I | Full regressions, offline scenario, quality gates, paired benchmarks, platform limitations and handoff. |

Use additive mission-specific version metadata in conversations.db. Prototype tables mission, grant, grant_event, objective, objective_revision, dependency, checkpoint and job_lineage. Enforce composite owner/project foreign keys, unique request receipts, activation-state compare-and-set and one transaction for job lineage plus acceptance. Run migration with writers serialized and refuse unknown versions. Back up all three stores before upgrade, test failure and reopen an isolated restore. Avoid a destructive downgrade. Compare ordinary CLI startup and chat with the pre-M5 harness. Measure scoped status, grant checks and graph traversal at 100, 1,000 and 10,000 objectives. Set query-count, depth, output and iteration gates before adopting latency targets.

Checkpoint A–C together after authority/storage review, D–G after model and recovery fixtures, and H–J after integration. Stop the affected gate on a frozen-interface conflict, cross-project disclosure, widened authority or uncertain unreconciled effects.

## Decision register

| Classification | Decision |
| --- | --- |
| Confirmed owner requirement | Expansive objective formation within an approved mission, standing authority within explicit bounds, no self-granted permission, free-only routing, production self-modification subject to separate approval, 6B minimum primary general-purpose model. |
| Established architectural constraint | M4 owns execution and exact-action approval. Three stores retain existing responsibilities. Platform and live-model claims need target evidence. |
| Recommended engineering choice | Foreground supervised execution and local evidence only. Start with arithmetic and knowledge inspection. |
| Confirmed owner requirement | Standing grants use explicit local-owner terminal approval, expire after 30 days by default, require interactive renewal and carry no default total action-count cap. |
| Deferred to M6 or later | Unattended research, wider tool or data access, outbound connectors, deployment and client networking. Each capability needs independent policy and platform acceptance. |


## Completion decisions

- Discovery uses exact granted evidence IDs, current Knowledge Web gaps and a bounded page of qualified research metadata. The planner selects a local inspection. No authored research text can authorize an action.
- Plan repair appends a revision within the same capability and exact resource. It preserves required dependencies, completed receipts and uncertain jobs. Known-no-effect retries have a per-objective repair bound.
- Project decisions are owner-confirmed append-only history. Source revisions, rationale and single-successor supersession remain inspectable. Project decisions grant no operational authority.
- Retain mission schema 2 and add a separately versioned extension in the same conversations database. The extension initializes transactionally alongside its first use. Existing M4 tables and frozen contracts stay compatible.
