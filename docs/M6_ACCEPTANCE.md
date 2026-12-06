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
