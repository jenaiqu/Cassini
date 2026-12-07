# M6 local implementation checkpoint

Started from clean local main at `1911e4f`. Owner decisions M6-01 and M6-02 supersede the older pending rollout recommendations for the implementation scope. [Decision register and authority matrix](M6_DECISIONS.md)

| Packages | Evidence and remaining scope |
| --- | --- |
| A–B | `60ad16c` implements durable local opt-in, a manual and automatic-launch entry point, lease ownership, pause, stop, cancel and queued-job recovery. The operating-system registration adapter remains pending. |
| C | `60ad16c` and `d932602` add bounded polling, three cadence profiles, disk backpressure and foreground priority within one runtime. Cross-process priority, richer telemetry and Windows sleep integration remain pending. |
| D–F | `60ad16c` performs a bounded diagnostic scan and commits findings with its cursor. It coordinates one approved mission child per schedule. Explicit retry handles blocked admission and uncertain attempts require M4 inspection. Continuous scan coordination, broader research-session orchestration and recovery policy remain pending. |
| G | `60ad16c` records closed experiment specifications and compares a verified M4 arithmetic receipt against an oracle. Supports cancellation and scoped inspection. Software execution remains deferred to separately approved Stage 3. |
| H–J | Both commits add CLI, fault cases and a reproducible benchmark. Full local regression passed. Remaining integration and workstation gates are open. |

## Verified locally

The tests reject automatic startup by default, denied consent and a failed startup audit. Two concurrent starts yield one worker lease. A subprocess exit between job linkage and claim leaves a queued job. A replacement worker resumed its original identity and recorded exactly one attempt. A stale worker and a direct job call could not claim the linked job. An interrupted attempt was held for reconciliation. Revocation, expiration, cancellation and synthetic disk pressure prevented new execution. Maintenance audit failure rolled back the cursor and findings. Duplicate experiment specifications reused one identity, and evaluation required a verified receipt under its recorded grant.

`740 passed in 21.86s`. Ruff, both size checks, compilation, the recorded CLI smoke and six M3 synthetic evaluation cases passed. Frozen contracts, architect-owned security modules and the previous tests and specs matched the baseline.

## Performance

Run `python -m tools.m6_bench` to reproduce the disposable deterministic workload. Linux x86-64, Python 3.12.14, SQLite 3.53.1, three reported CPUs. Results are median / nearest-rank p95 milliseconds over 11 measurements after two warmups.

| Operation | ms |
| --- | --- |
| Status | 0.308 / 0.508 |
| Empty tick | 0.532 / 0.772 |
| Verified arithmetic tick | 13.405 / 15.596 |

The fixture made zero provider calls. Process current RSS was 23,640 KiB before and 23,992 KiB after. The verified tick includes durable scheduler and M4 transitions. This is a synthetic local measurement with no paired timing baseline. It supplies no evidence of workstation model performance or sandbox isolation.

## Remaining release gates

Native startup registration, resource coordination across processes, automatic maintenance cycles and fuller research and recovery orchestration remain incomplete. Windows ACLs, restore, native startup and live 6B-or-larger inference require the target workstation. Stage 3 requires separate authorization and tested isolation. M7 remains separately commissioned.

[Operations](M6_OPERATIONS.md) · [Isolation review](M6_EXPERIMENT_ISOLATION.md) · [M6/M7 boundary](M6_IMPLEMENTATION_PLAN.md#m6m7-boundary)

M6 PARTIALLY COMPLETED — REMAINING WORK DOCUMENTED

## Completion campaign from ad5274f

`8cd7a02` adds per-user Linux native startup, cross-process reservations, recurring maintenance and bounded research. `ed279fa` hardens startup path and conflict handling. The final documentation checkpoint records the following results.

| Campaign gate | Test evidence |
| --- | --- |
| Startup and shutdown | Default automatic launch denied. Isolated Linux XDG entry installed and removed idempotently after explicit opt-in and confirmation. Foreign entry preserved. Existing pause, stop, durable lease and competing-worker tests passed. |
| A · Durable research | Calculation followed by dependent scoped evidence inspection, with a worker restart in between. The final checkpoint retained both verified M4 receipts and the session completed. |
| B · Evidence change | A queued read was reclaimed after lease expiry and its evidence changed. M5 repaired the plan inside admission, cancelled the old job before any attempt and M4 verified the replacement. The completed calculation remained part of the final checkpoint. |
| C · Contention | Another process held a foreground reservation. No background slice was admitted. Terminating that process released the reservation and eligible work finished. Shared-runtime priority and one-attempt recovery also passed. |
| D · Authority and cancellation | Existing expiration, revocation and uncertain-attempt fixtures passed. Cancelling research before admission produced zero jobs. Old lease epochs cannot claim newly fenced work. |
| E · Maintenance continuity | Recurring diagnostics reopened after restart, collected a changed revision while retaining the older finding and stopped after cancellation. The audit failure rollback fixture still passed. |
| Experiments | Existing deterministic receipt and scope tests passed, including duplicate specification, cancellation and rejection of command fields. They verify only the existing control and evaluation path. |

**747 passed in 20.90s.** Ruff, compilation, both size checks, six synthetic evaluation cases, CLI smoke and 93 protected baseline comparisons passed.

Release acceptance remains open. The research coordinator runs bounded existing objective graphs with verified receipts. It does not independently formulate new hypotheses or verify scientific conclusions. Maintenance records scoped gaps, retirement and changed evidence snapshots. Fuller duplicate, broken-reference and procedure diagnosis still needs coverage. Coordinated grant loss handling and targeted stale-read repair passed. Automatic retry/backoff and breaker policies remain incomplete. Cross-process reservation coverage is limited to chat, extraction and scheduler slices sharing a private POSIX data directory. Broader CPU/VRAM telemetry, cross-directory fairness, Windows native startup, Windows privacy and restore, and live 6B+ model evaluation remain open. Stage 3 requires separate authorization and demonstrated isolation. M7 has not begun.

[Paired performance](M6_PERFORMANCE.md) · [Operations](M6_OPERATIONS.md) · [Recovery](M6_SECURITY_AND_RECOVERY.md)

## Final lightweight pass from 6439770

| Checkpoint | Verified behavior |
| --- | --- |
| `7e2a105` | New schedules have two automatic retries for confirmed SQLite contention, with persistent 5- and 10-second backoff. Existing schedules retain their stored budget. Restart preserves the deadline and attempts. Revocation and suspension prevent retries. Unresolved effects remain with M4 reconciliation. Exhaustion is visible in schedule state and audit history. |
| `1fb312f` | Background admission requires Linux aggregate CPU below 95%, at least 256 MiB available RAM and 64 MiB free on the data volume. Samples older than five seconds and unavailable measurements defer work. CPU sampling uses a 20 ms interval before acquiring the database write transaction. |
| `f4fb1b4` | Maintenance keeps its existing cursor and durable finding history. It checks current revisions, pinned sources, bounded relationship references and same-kind normalized duplicate candidates within approved targets. It inspects up to 32 edges in each direction per target and records when the limit is reached. It preserves original records and historical revisions. |

The focused suite exercised recovery exhaustion, restart, authority changes, telemetry backpressure, diagnostics scope and cursor continuity. The full regression run reported **763 passed in 25.97s**. Ruff, both size checks, compilation and all 94 protected baseline comparisons passed. The closing documentation checkpoint and working-tree status are recorded in [HANDOFF.md](../HANDOFF.md).

Remaining M6 gates include workstation validation of Windows startup, ACLs and restore, live 6B+ evaluation, and broader research and operational integration. Systems without Linux CPU and memory measurements defer background work. GPU telemetry, cross-directory coordination and comprehensive historical graph diagnostics remain open. Recovery is limited to confirmed SQLite contention. Stage 3 remains disabled.

Recommended next task is Windows workstation validation of owner-controlled startup, private storage and restore, followed by a Windows resource adapter backed by native tests.

**M6 PARTIALLY COMPLETED — REMAINING WORK DOCUMENTED**

## Windows compatibility and recovery pass from 2d6b2c6

Implementation checkpoint `22e58f2`. This pass ran on Linux. The Windows kernel and filesystem integration tests were skipped, and no Windows registry, ACL, sign-in or process termination was exercised.

| Area | Evidence and remaining gate |
| --- | --- |
| Telemetry | Added Windows CPU counters from `GetSystemTimes` and available physical RAM from `GlobalMemoryStatusEx`. Disk uses the existing data-volume sampler. Mocked tests covered valid readings, missing readings, stale data, pressure and recovery. Keep the existing thresholds. Verify native readings and processor-group coverage on the target. |
| Startup | Added a per-user Windows Run adapter and actual registry readback. In-memory tests covered default-off behavior, repeated changes, conflict preservation and interruption after a write. The adapter uses isolated Python and expects an installed package. Quasar still blocks Windows registration changes and worker admission through the existing privacy and owner-consent gates. |
| Private storage | Added read-only ACL diagnostics. Tests exercise conservative descriptor parsing and rejection of unrelated principals. Effective Windows access, parent protections, inheritance, credentials, backups, temporary files and sidecars need validation with a separate local account. Existing ACLs were left intact. |
| Restore | Disposable three-store SQLite backup and restore verified checksums, database integrity, rollback after injected interruption and rejection of corrupted backups. Linux mission fixtures preserved checkpoint history, audit and receipts and rejected a standing grant bound to the source file. Inspect restores offline. Windows restore privacy and authority continuity remain pending. |
| Recovery | Existing Linux tests cover process death, fencing, cancellation, reservation cleanup, retry limits, grant loss and uncertain effects. Native Windows process reservations and termination testing remain open. |

A regression run exposed a maintenance gap for relationships that point to a revision beyond the inspected entity's current revision. A bounded lookup now detects that corruption from either direction. Existing tests and frozen contracts were preserved.

**M6 PARTIALLY COMPLETED — REMAINING WORK DOCUMENTED**

## Final implementation and integration campaign from 0c7d037

| Scenario | Executed evidence |
| --- | --- |
| A · Research | M5 discovery selected an unresolved in-scope claim and created its session atomically. After restart, the report recovered one verified M4 evidence receipt with exact entity and revision, zero recorded references and no claim verification. Existing multi-step fixtures completed dependent arithmetic and evidence reads. |
| B · Changed evidence | Existing interrupted queued-read regression passed. The scheduler cancelled invalid unstarted work, kept the completed calculation and verified the revised evidence read. |
| C · Authority interruption | Revocation, grant expiry, stale epochs and cancellation denied new execution. Completed receipts survived. Discovery with a revoked grant failed. |
| D · Contention | POSIX process death released a competing reservation, and queued work resumed. A new regression deferred admission when resource measurements aged before the lease was renewed. |
| E · Maintenance | Existing restart and cancellation fixtures passed. New tests identified a contradiction candidate and a relationship pinned to an older endpoint revision without changing the evidence. |
| F · Exhaustion | Scheduler and recurring maintenance tests verified durable backoff and exhaustion. Maintenance resumed its retry budget after reopening, tried at 0, 5 and 15 seconds, and rolled back scan results before recording each failure. Uncertain M4 attempts remained subject to reconciliation. |

Implementation checkpoints are `93c173f` and `058b787`. Starting baseline reconfirmed at 775 passed and 2 skipped. Final Linux regression was **780 passed, 6 skipped in 23.82s**. Ruff, compilation, both size checks, CLI smoke and 97 byte-for-byte protected baseline comparisons passed. The full suite included migration rollback, restore, concurrency and security regressions.

Windows native tests executed: zero. The six skips cover kernel telemetry, filesystem descriptor readback, isolated registry readback, process termination during a SQLite write, private restore and sidecars, and effective access denial from an unrelated identity. Existing mocked Windows cases passed on Linux. Native enforcement of owner and ancestor protections, protected credentials and temporary artifacts, actual sign-in, worker reservation and restore authority continuity remain gated. No production startup or database was used.

Research remains local and exact-scope. Discovery opens a single bounded evidence objective and existing M5 graphs provide the multi-step path. Broad autonomous planning, external evidence acquisition, real-model verification and deployment readiness remain open. Stage 3 is disabled. The M7 handoff depends on a reviewed Windows workstation drill and authorized live 6B+ evaluation. M7 remains separately commissioned.

[Performance](M6_PERFORMANCE.md) · [Windows procedure](M6_OPERATIONS.md#final-campaign-commands) · [Recovery safeguards](M6_SECURITY_AND_RECOVERY.md#final-integration-safeguards)

**M6 PARTIALLY COMPLETED — REMAINING WORK DOCUMENTED**

## Extended campaign and local Model Manager from 384f15c

| Checkpoint | Verified evidence |
| --- | --- |
| `acc72cf` | Connected to deterministic Ollama and llama.cpp loopback services. Verified installed model discovery, activation and explicit inference, profiles, confirmed Ollama residency, durable switching, rollback and in-flight request pinning. Registered GGUF files by path, streamed a checksum, detected missing files and rejected truncated input. |
| `0cbcd72` | Tightened Windows startup path checks and protected conflicting registry values during an update. Registry operations exercised through mocks on Linux. |
| `cb9b767` | Reclaimed mission capacity after permanent grant loss by cancelling linked, unstarted jobs without an attempt. Tests covered loss at selection and immediately before claim. |
| `83f18e7` | Refused unsafe saved model endpoints and non-private POSIX settings before routing, rejected remote Windows GGUF path syntax and restored the lightweight CLI startup path. |

The manager adapts the existing gateway and stores local selection metadata in the usage database. It preserves the legacy configuration for other roles and restores the legacy chat routing on disconnect. GGUF metadata identifies a file and records an operator-declared association. It supplies no proof of the server's loaded file bytes or model compatibility. Runtime installation and managed process launch remain gated.

The baseline on Linux was 780 passed and 6 skipped. The final run was **797 passed, 6 skipped in 29.67s**. The skips required native Windows telemetry, ACL, registry, writer-death and isolated restore or unrelated-identity access tests. Ruff, both size checks, compilation, disposable CLI smoke, and 99 protected baseline comparisons passed. Migration, backup/restore, concurrency and authorization checks ran in the full suite. Neither local service responded on its default port here, and no live model inference or native Windows validation was performed.

The next release dependency is the documented Windows workstation drill and owner-approved live 6B+ inference evaluation. Broader local research automation and external acquisition stay outside the verified scope. Stage 3 remains disabled. M7 production implementation has not begun.

[PowerShell model setup](M3_LOCAL_MODEL.md#connect-a-local-model-from-powershell) · [Defect register](M6_SECURITY_AND_RECOVERY.md#extended-campaign-defect-register) · [Performance](M6_PERFORMANCE.md#local-model-manager-and-cli-startup) · [M7 dependencies](M6_IMPLEMENTATION_PLAN.md#m7-handoff-dependencies)

**M6 PARTIALLY COMPLETED — REMAINING WORK DOCUMENTED**
