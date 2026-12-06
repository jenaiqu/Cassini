# M4 operational intelligence acceptance

The implementation began from clean local main at `ba474ab`, which passed 673 tests in 15.22 seconds in this session. Quasar now accepts explicit operational requests, validates typed plans, resolves effects, records owner approval and verifies committed results. The only writable capability creates one private SQLite scratch note. [Operator guide](M4_OPERATIONS.md)

| Packages | Implementation checkpoint | Verified behavior |
| --- | --- | --- |
| A–B | `bd6a9fa` | Closed capability vocabulary, immutable action representation and bounded plan validation |
| C–E | `9e41b31` | PermissionBroker integration, resolved action fingerprint, durable grant and transactional private scratch creation |
| F–G | `2ef4491` | Free-only planning and scoped evidence, explicit dependency staging, shared operations service and CLI |
| H | `dd1f06d` | Terminal approval, indexed paging, process death, recovery, audit faults and access isolation |
| I | Final acceptance checkpoint | Benchmarks, complete regression, operator guide and handoff |

## Trust and migration

The catalog maps fixed names and versions to typed arguments and trusted effects. The existing broker evaluates the lower of the system and task modes. Scratch creation also requires an action-specific foreground owner grant. The binding includes the local account, project, database file identity, arguments, capability version, effect, job and policy. A granted action cannot be substituted or replayed after use. Concurrent claims serialize through a SQLite write transaction. All enabled persistent effects commit note, approval consumption, verified attempt, result and audit together. SQL constraints bind the insert to a matching live grant and attempt. Private inputs are screened. Operational data and audit are accessible only within the trusted local profile and selected scope through the service.

Operational schema 3 is initialized lazily in separate tables inside conversations.db. Transactional migrations add plan links and scope/listing indexes. Existing conversation events remain under their original schema. A conflicting or newer operations schema fails independently of conversation inspection. Explicit read-only or planning calls do not launch a background worker.

The job progresses from proposed or awaiting approval to queued, running and verified completion. Rejection and cancellation finalize without effects. When an operator reconciles a running job, the SQLite writer lock orders recovery with the worker's write transaction. Either verified completion already committed, or recovery prevents a later write. An unexpected durable artifact or unknown capability yields recovery_required. This is a local SQLite guarantee. External effects have no enabled adapter. A failed startup or completion write does not silently retry the requested action.

## Verified acceptance cases

| Pre-M4 scenario | Evidence in this checkout |
| --- | --- |
| A, B | Explicit multiplication and evidence inspection require zero provider calls. A fake planner produced a durable draft. Staged calculation consumed the verified result of its predecessor. Malformed and authority-bearing drafts were rejected. |
| C, D, E | A disposable controlling terminal approved the displayed content and project. A piped answer, absent approval, expired grant, replay and changed arguments were rejected. A scoped receipt and proof survive restart. |
| F, G | Child termination after claim, inside the write transaction and after completion recovered the expected state. Two independent connections racing on one request produced one logical job and one completed attempt. |
| H, I, J | A retrieved instruction had no authority. Private and foreign project content stayed out of the planning request. Invalid planning results did not submit jobs. Declared-paid adapters were filtered before construction. |
| K, L | Exact-scope inspections and approvals denied foreign project IDs. Migration rolled back on injected DDL failure. An isolated SQLite restore preserved receipts and audit. Copied-file identity invalidated an unspent scratch grant. |
| M, N | Controlled evaluation ran solely with fake providers. CLI and direct service produced identical scoped receipts. Live target evaluation awaits approved local hardware and model. |

Fault injection exercised rejected audit writes, silent skipped audit writes, rejected note inserts, failed readback and cancellation between attempt claim and verification. Frozen contracts, architect-owned permission/spending code, original tests and specs were byte-identical to baseline. Final suite **697 passed in 18.33s**. Ruff, both size checks, compilation, eight subprocess CLI checks and six synthetic model-evaluation cases passed.

## Remaining limits

- Scratch requires a verified private POSIX profile and a controlling terminal. Windows ACL, workstation restore and live local-model evaluation remain outstanding. The runtime assumes processes under the local owner account are trusted. The grant expiry uses local wall time and rejects clocks earlier than issuance. Detecting clock rollback within the active window requires an independent trusted time source.
- Recovery supports bounded local effects, one attempt per job and explicit reconciliation. After confirmed nonexecution, a new attempt requires a new request and fresh approval. In-place database rollback can restore earlier grants and is outside the supported restore procedure. Restore into a separate private directory.
- The catalog is intentionally small. Model plans can stage typed math dependencies and cite scoped knowledge. Broader interpretation and standard synthesis remain in the existing conversation runtime. Remote clients, external tools, broad standing grants, autonomous objectives and paid routing remain deferred.
- Before the post-M4 optimization pass, preserve the current benchmark fixtures and isolate filesystem timing variance with paired runs on stable hardware. Include Windows privacy and restore tests before enabling Windows writes. [Pre-M4 acceptance plan](PRE_M4_ACCEPTANCE_PLAN.md)

[M4 performance and reproduction](M4_PERFORMANCE.md)
