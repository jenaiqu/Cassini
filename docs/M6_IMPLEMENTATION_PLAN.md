# M6 implementation plan

Begin on a separate implementation assignment. Build in the order below, keeping migrations additive and using disposable fixture stores in tests. Acceptance gates are defined in the [acceptance plan](M6_ACCEPTANCE_PLAN.md).

| Package | Depends on | Deliverable and state | Authority, failure and acceptance |
| --- | --- | --- | --- |
| A · Lifecycle | M4/M5 | Versioned schedule and slice receipts beside operations. Explicit start/stop and due-work queries. | Bind owner/project/mission. Schema failure freezes admission. Prove restart identity and indexed scans. |
| B · Lease and cancellation | A | Fenced renew/reclaim, atomic job linkage, durable cancellation. Reuse M4 operation receipts. | Recheck grant during claim. Race workers and revocation, kill a worker around commits and prove one verified effect. |
| C · Resource coordination | A,B | Admission profiles, bounded telemetry, backpressure and common inference reservation. | Fail closed for required unknowns. Test headroom, interactive demand and sleep. Measure delay and idle overhead. |
| D · Knowledge maintenance | A–C | Batched read-only checks, cursors and findings. Reuse graph, revisions and learning. | Preserve conflicts and history. Roll back finding/cursor together. Benchmark selective and wide fixtures. |
| E · Recovery | B,C | Classified failures, scoped breaker, durable retry budget and reconciliation. Reuse M5 bounded repair. | Retry only known no-effect work. Test interrupted, uncertain, denied and exhausted cases. |
| F · Research sessions | B–E | Scoped question, evidence receipts, stopping rules and checkpoints. | One verified slice at a time. Test terminal states, pause/resume and stale grant. Count actual calls. |
| G · Experiments and evaluation | F | In-process fixtures, deterministic calculations, independent rubric and evidence. | Existing registered capabilities only. Report correctness separately from timing and hardware evidence. |
| H · CLI | A–G | Explicit launch/stop, profiles, status, cancellation, recovery and diagnostics. | Protect project scope on every lookup. Inspection uses zero inference. Measure cold and idle paths. |
| I · Security and fault gate | A–H | Concurrent, interrupted and adversarial regression fixtures. | Keep M4/M5 boundaries intact. A failure in authority, audit or recovery blocks rollout. |
| J · Acceptance | I | Paired benchmark, platform matrix, operator guide and reproducible handoff. | Record verified local behavior and pending target gates separately. |

Checkpoint A–B after migration, authority and lease tests, C–E after resource and recovery tests, F–H after the local demonstration, then I–J after full regression. Preserve the baseline contracts and ordinary CLI behavior. Make benchmark comparisons with identical fixtures and separate query/claim counts from wall time. No timing target overrides an authorization or durability gate.

## M6/M7 boundary

M6 should prove explicit-owner-started background coordination, one trusted executor, local research with bounded slices, safe maintenance diagnosis, failure recovery and reproducible synthetic evaluation. M7 handles broader integration and workstation acceptance, including actual Windows permissions and restore, measured 6B-or-larger inference under competing load, and operator rollout. Enable unattended host startup only after platform verification, demonstrated cancellation and resource limits, restore with stale authority rejected, and an owner-approved deployment policy. New external capabilities and isolation for software experiments remain separately commissioned. Prism, mobile access and production self-modification require their own scope.

## M7 handoff dependencies

| Capability | Current evidence and acceptance dependency |
| --- | --- |
| Local inference and conversations | CLI discovery, selection, switching, profiles, audit and failure recovery verified against deterministic loopback services. Verify a real 6B+ model with the existing evaluator and a resumed disposable conversation. [Model guide](M3_LOCAL_MODEL.md) |
| Knowledge, missions, research and background | Local scoped discovery, verified receipts, maintenance, bounded retry, cancellation and recovery verified. Retain the existing exact-scope controls. External acquisition and more general planning remain separate. [M6 acceptance](M6_ACCEPTANCE.md) |
| Workstation privacy, startup and restore | Disposable Windows tests are prepared. Verify effective access under separate identities, actual registry and sign-in behavior, all-store restore and worker lifecycle before enabling deployment. [Windows procedure](M6_OPERATIONS.md#final-campaign-commands) |
| Execution and release | Keep Stage 3 disabled and use the current M4 authorization boundary. Require clean protected-file comparison, the regression suite, platform evidence and an explicit owner deployment decision before unattended rollout. |

The next assignment is the documented disposable Windows acceptance drill and approved 6B+ inference evaluation. M7 production implementation remains separately commissioned.
