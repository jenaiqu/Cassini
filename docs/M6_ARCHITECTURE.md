# M6 background intelligence architecture

Design baseline is local main at `b8bd78a` with foreground missions from `2889f8d`. M6 builds on the same Quasar runtime, Knowledge Web, CLI, capability registry and three SQLite stores. The approved implementation and acceptance sequences are described separately. [M5 acceptance](M5_ACCEPTANCE.md) · [Implementation plan](M6_IMPLEMENTATION_PLAN.md) · [Security and recovery](M6_SECURITY_AND_RECOVERY.md)

## Coordination and durable state

A background coordinator selects a bounded continuation of an existing mission. A schedule identifies node, local owner, project, mission, objective, grant and resource profile. Explicit owner start and stop controls govern schedules. A research objective is intent, while a linked M4 job is the executable action. Keep M5 discovery and repair as bounded calls. M4 remains the sole claim, execution and verification service. Foreground work and worker work share the same policy and rate limits. Keep one live continuation per objective. Give interactive work priority, then choose eligible missions using oldest-served time, explicit priority and a stable ID tie-break. Blocked work does not occupy a worker.

Keep additive scheduler schema and per-slice receipts in conversations.db beside M4 and M5. Proposed records are schedule (scope, enablement, due time, policy), lease (worker ID, monotonically increasing epoch, deadline), slice (durable key, phase, job/checkpoint links, disposition), and research session (limits, stop cause, cursor, disposition). Index due work by owner/project, enabled state and due time. Revalidate schema before updates and serialize migrations. Keep content and revision provenance in brain.db, and usage in usage.db. Store IDs and digests across databases. A missing cross-store reference is reconciled explicitly.

Inside a short SQLite reservation transaction, select eligible work and claim a new lease epoch. Each later state write must match that epoch. Commit a stable slice/request key before admission, and link an M4 job in the same transaction as its admission. Recheck live scope, grant, objective cancellation, dependencies and ownership before admission and in M4 at claim and commit. A lease permits scheduling only. It conveys no grant or approval. Notifications wake the local coordinator on submit, cancellation or resource change. A bounded timer is the fallback across processes. Idle waiting must block without spinning. Hook process shutdown and system sleep into stop-admission, cancel or drain, persist, and recover on restart. [State and failure rules](M6_SECURITY_AND_RECOVERY.md)

## Resources and platform

Profiles change admission ceilings only. Start with one inference slot shared with interactive requests. On a new interactive request pause background admission and yield between slices. Keep bounded queue depth and per-mission backpressure. Tune sample interval and caps from fixtures and target telemetry.

| Profile | Background admission |
| --- | --- |
| Idle | One small slice only after a configurable idle period. Yield immediately on interactive demand. |
| Balanced | One slice when all available headroom checks pass. Reserve capacity for interactive work. |
| Performance | Allow more independent deterministic work only after contention tests justify it. Keep the inference slot limit and all safeguards. |

Sample free disk and available system RAM before costly work. For inference require backend-specific VRAM/offload capacity evidence. Treat unavailable required telemetry conservatively. Suspend admission below a configurable headroom floor and use hysteresis for resumption. CPU load and temperature may defer work where reliable. Use OS/backend observation only. Never change hardware settings. Measure event-to-start delay, idle wakeups, inference wait, starvation, disk growth and peak memory. Report telemetry omissions as unknown.

Use a platform-neutral worker state machine and Windows/Linux adapters for clock, telemetry and start/stop events. Start with an explicitly launched worker session. Windows service installation and unattended host startup require target acceptance. After sleep or clock anomalies recheck grant, lease and current resources before resuming. Windows ACL verification and three-store restore are open. The reported i5-10400, GTX 1660 6 GB and 16 GB RAM are planning inputs. Verify hardware and assess an approved quantized primary model of at least 6B using measured offload, latency, throughput, memory and plan quality.

## Knowledge maintenance and local research

Maintenance uses paged, incrementally checkpointed reads. Scan stable entity IDs with a persisted cursor and high-water mark for each run. Subsequent changes enter the next scan. Inspect duplicates, dangling references, contradictions, stale claims, revision ordering, procedure validity, provenance, retrieval quality and gaps. Output qualified findings with exact revision references and deterministic deduplication. Advance the cursor atomically with finding receipts, or use explicit staged delivery when the finding belongs in another store. Scheduler metadata and diagnostic receipts are the only writes from the read-only scan. Knowledge changes go through an existing authorized proposal and review path. Retain conflicting and historical records.

A research session starts from an approved M5 objective. Persist a precise question, scope, success condition, elapsed-time and iteration limits, evidence cursor and stop cause. Each slice gathers authorized local evidence or runs a registered deterministic calculation, records method and provenance, and checkpoints. Evaluate the success condition against verified outputs and report unknowns explicitly. Use M3 learning to propose useful retention without elevating a model-generated conclusion. Stop on success, deadline, budget, cancellation, grant loss or an unresolved block. Resume by reconciling receipts and rechecking authority. The first session uses existing local data and synthetic inputs.

## Experiments and evaluation

M6 experiments are bounded calculations, in-process synthetic evaluations and authorized read-only inspections with isolated fixture state. Pin fixture IDs, versions and seeds. Keep production data and inference credentials out of synthetic fixtures. Software experiments requiring process or file capabilities need a separate owner decision and isolation design. Production changes require separate approval.

Report answer accuracy, evidence traceability, useful verified work, efficiency and reliability independently. Use fixed golden fixtures and held-out challenges scored against a reference result or independently reviewed rubric. Record inputs, versions, seeds, scope, expected results, actual outcomes, resource use and discrepancies. Security and persistence gates are mandatory regardless of the model score. Compare baseline and candidate with the same fixture and separate synthetic performance from workstation measurements. [Acceptance plan](M6_ACCEPTANCE_PLAN.md)
