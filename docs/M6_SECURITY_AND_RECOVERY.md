# M6 security and recovery contract

## Authority and commit boundaries

A schedule cannot mint authority or runtime capabilities. At registration and each slice, resolve scope from stored owner/node/project, reread mission and exact grant, check cancellation and prerequisites, and pass typed arguments through the M4 broker and verifier. Preserve the 30-day default, owner-only terminal issuance and renewal, no default total action cap, and existing rate and concurrency limits. Require exact action consent for scratch creation. Background eligibility initially includes existing local arithmetic and scoped evidence inspection. It excludes secret-bearing exports, paid dispatch, remote actions, and arbitrary process or filesystem capabilities.

Before building a coordinator, prove that a reclaimed lease cannot admit an old slice and that direct job claim cannot skip current scheduled-work checks. Put scheduler lineage, lease predicate and authorization checks in a shared transaction with admission or claim. Reuse M4's execution boundary for completion. A cancelled slice cannot commit a new effect after its cancellation wins the writer transaction. An already committed result survives grant revocation. Validate any capability-specific source bindings again at execution. Keep the provider and observation paths separate from grant issuance.

## Disposition and recovery rules

| Durable view | Next action |
| --- | --- |
| Reserved schedule, no committed slice | Reclaim after lease deadline and epoch change. Safe to compute a fresh selection. |
| Slice committed, no linked job | Continue admission with the same stable request key and fresh checks. |
| Linked queued job, no attempt | Recheck current authority and resume through M4. After loss of grant or cancel, stop and record the reason. |
| Started local transaction | Reconcile through M4. Inspect job, attempt and verification. Lease expiry by itself supplies no evidence of nonexecution. |
| Verified completion, missing scheduler acknowledgment | Attach the original receipt and advance checkpoint. Never run it again. |
| Definite no effect | Retry only when repair proves eligibility and current authority. Use durable attempt identity and bounded backoff. |
| Possible or unknown effect | Persist reconciliation required. Freeze repetition and escalate to the owner with evidence. |
| Invalid storage, unsupported schema or missing references | Pause affected admission and preserve bytes. Require diagnosis, isolated restore or owner-directed remediation. |

Persist an error class and a bounded recovery budget per objective/window. Back off transient SQLite contention and resource pressure. Expired authority waits for owner action. Repeated failures or invariant violations open a scoped circuit breaker. Reset only after fresh evidence and an explicit bounded probe. Use existing M5 repair's no-effect bound, and account for attempts across process restarts. Avoid nesting repair loops. Record selected strategy, known effect disposition and verifiable result. A submitted repair alone cannot mark an outcome successful.

Cancel by recording a durable stop request first. Wake the worker, block new admissions, and route active jobs to existing cancellation or reconciliation. A provider response arriving after cancellation cannot advance the research state. If a backend cannot interrupt a call, keep its resource reservation until it returns or times out. Shutdown uses the same protocol and preserves incomplete states. When restoring into an isolated directory, restore all three databases together after quiescing writers and reestablish local authority. Reopen in inspection mode and reconcile outstanding lineage. Prove identity and provenance continuity before re-enabling any schedule.

Audit bounded metadata including owner, node, scope, objective, lease epoch, grant ID, resolved capability version, reason and receipt IDs. Screen untrusted text and omit credentials, raw prompts and private note bodies. Retain revision history. Existing M3–M5 security, isolation and rollback fixtures remain release gates.

## Completion implementation notes

The background epoch remains the authority gate. POSIX resource reservations add process-lifetime coordination without conveying an execution permit. Kernel lock release on process exit is independent of database lease expiry. Linux desktop registration is separate from the local startup opt-in and uses an owner-confirmed per-user entry. The unsupported Windows path remains disabled.

Research checkpoints reference M4 job IDs and versions. If the scheduler dies after verification but before updating the research checkpoint, the next tick reads the original receipt. The changed-evidence regression reclaims a queued read, cancels its old unstarted job and atomically inserts a repaired revision and linked replacement. It preserves the completed calculation. Changes after binding can still stop a claim. Unknown attempts remain held for M4 reconciliation.

## Final integration safeguards

Recorded research findings require a verified M4 attempt and matching job, objective revision, mission, project and owner. Evidence findings report the recorded entity revision and reference count. The report does not establish the underlying claim. Discovery and session creation commit together, so failed audit writes do not leave runnable discovered work behind.

Recurring maintenance spends the same two-retry limit and 5- and 10-second backoff used by the scheduler for SQLite contention. A failed scan rolls back findings and the cursor before persisting its retry deadline. Exhaustion disables the recurring task. A diagnostic rejection stops the task without retry. Audit or integrity failures that cannot be classified roll back the enclosing write and surface to the caller. Maintenance findings do not modify evidence.

Resource admission checks freshness after entering the SQLite writer transaction. Native Windows resource samples defer when aggregate CPU would cover only one of multiple processor groups. Windows startup remains protected by the existing privacy and owner-confirmation gates. Diagnostic access probes use the current Windows identity and request existing-object handles without changing ACLs. Run separate probers as the owner and an unrelated unprivileged account before considering an operational privacy adapter.

## Extended campaign defect register

| Severity | Finding | Resolution and evidence |
| --- | --- | --- |
| High | Permanent standing-grant loss could leave a linked but unstarted job queued and occupy the mission's admission slot. | On permanent loss, retire the queued job in the scheduler transaction only if it has no attempt. Tests revoke before selection and immediately before claim. Temporary mission suspension and started or uncertain attempts keep their existing handling. |
| Medium | A conflicting Windows startup value could appear between confirmation and the registry mutation. | Recheck the expected value through the write handle and preserve the conflict. Registration checks paths before resolving and again after confirmation. Linux-compatible tests exercise validation and the conflicting-value branch. The actual Windows registry remains unverified. |
| Medium | A saved endpoint or insufficiently private POSIX settings could otherwise become a route when starting a new chat. | Validate saved endpoints against the numeric loopback policy and check populated settings storage before applying them. Tests verify zero requests after unsafe saved configuration. Model settings contain identifiers and status, with no persisted model-test prompt or response. |
| Low | Eager Model Manager imports increased CLI startup cost. | Defer imports to the relevant commands. See the paired measurements in [M6 performance](M6_PERFORMANCE.md). |

The Windows checks are conservative input and path validation. Effective ACLs, protection of ancestor paths, local console ownership, and actual worker termination and reservation behavior require native acceptance. Existing gates remain enforced.
