# M5 persistent intelligence architecture

The baseline is clean local main at `0555f5f`. M4 already owns capability resolution, permission decisions, exact-action consent, execution and audit. Pre-M5 made step admission atomic and added explicit recovery for interrupted planning. M5 should add durable intent above those boundaries. [M4 acceptance](M4_ACCEPTANCE.md) · [Pre-M5 hardening](PRE_M5_HARDENING.md)

## Identity and authority

A mission is an owner-approved purpose with measurable success conditions, an exact project, excluded outcomes, review date and revision. Its lifecycle is draft → active ↔ suspended → completed or revoked. Revocation is terminal. Scope expansion or a material change of purpose requires a new owner-approved revision. A project has a stable ID mapped to its existing normalized project key. Renaming a display label leaves that key intact.

An owner-issued grant has a stable ID, mission revision, subject, local node, exact project, explicit capability versions, permitted effects, argument constraints, expiry, usage limit and policy epoch. Record issuance, use, suspension and revocation separately in durable audit. Treat missing, stale or unknown clauses as denial. A proposed objective cites a mission revision and rationale. The service validates alignment using typed scope, allowed metric and effect ceilings. Subjective or ambiguous alignment enters review. A primary objective created by the planner has the same or narrower effective scope as the mission. Descendants intersect every ancestor's bounds.

At admission and claim resolve the M4 action again. Intersect the current mission, grant, objective ancestry, capability constraints and broker outcome. A grant never upgrades ASK or bypasses the owner-confirmed scratch flow. Limit initial standing grants to local arithmetic and exact-project evidence reads. Model output, learned content and imported provenance cannot issue grants. Suspend or revoke under the same SQLite writer lock as claim and grant use. Race semantics are determined by the committed order. A completed effect retains its receipt. A possible effect requires reconciliation.

## Objectives, planning and research

Store objective identity and immutable revisions with mission anchor, parent, purpose, metric, evidence references, origin, priority and status. Lifecycle is proposed, ready, active, blocked, suspended, completed, failed or cancelled. Only evidence against the stated metric completes an objective. Dependency edges express verified prerequisites. Reject cycles and cross-project joins. Bound graph depth and fan-out. Use optimistic expected revisions when adding edges or changing priority.

Reuse the M4 plan validator, staging and exact action bindings. A replan appends a revision with a reason, retained job receipts, changed assumptions and evidence. Rebind dependent steps and invalidate stale previews. A replan cannot erase an already attempted effect. Preview → resolution → authorization → job admission remains visible to the operator.

Project state contains milestones, open questions and decisions linked to source revisions. Link existing Knowledge Web records instead of duplicating their content. Research state tracks question, hypotheses, candidate tests, competing evidence, stopping criteria, budget and uncertainty. M5 uses reviewed local sources and synthetic fixtures. Prioritize by mission relevance, uncertainty reduction and effort, with deterministic tie-breaking. An unsupported result stays unknown. Use explicit learning proposals to record lessons, with stable provenance and existing M3 review. Execution and model confidence alone cannot establish a fact.

## Persistence and inspection

Keep mission, grant, objective, dependency, revision and checkpoint rows beside operation tables in conversations.db. Keep factual evidence in brain.db and usage in usage.db. Cross-store reads carry revision IDs. Commit operation lineage and receipt links with existing M4 admission. A later knowledge delivery is separately idempotent and reconciled by receipt. Store no credentials or raw model output in audit. Index status and cursor pagination by owner and exact project.

A checkpoint captures mission and grant revisions, objective and plan revisions, verified progress, pending job IDs, unresolved dispositions and the next proposed step. On restore, start in inspection-only mode and require a fresh authority epoch before work resumes. A cancelled or revoked objective cannot create a new job. Reconcile pending attempts through M4. Never infer completion from missing state or repeat an uncertain effect.

The permanent CLI should expose scoped mission, grant, objective, dependency, checkpoint, cancellation, resumption and evidence inspection over the shared backend. No separate scheduler or transport is required for the initial foreground demonstration. Windows remains a deployment gate for ACLs, backup/restore and scratch approval. A live primary general-purpose model must meet the 6B minimum and pass the target tests. [Target acceptance](PRE_M5_ACCEPTANCE.md)

## Evidence follow-up and decision history

Foreground discovery selects from the existing exact grant scope and records a revision-qualified evidence basis. Adaptive checks examine the latest evidence, recorded dependencies and the M4 attempt disposition. Repair appends a plan revision in the SQLite writer transaction. Completed receipts remain final. Expired or revoked grants, blocked prerequisites and unreconciled effects cannot authorize another claim.

Project decision history lives beside missions in conversations.db. Each confirmed record contains project, node, local owner, rationale, source revisions, approval and an optional superseded predecessor. An immutable unique predecessor link prevents concurrent forks. Source references remain in brain.db. Supersession updates the view through the successor record. It confers no execution rights. [Operational details](M5_OPERATIONS.md) · [Decision register](M5_IMPLEMENTATION_PLAN.md)
