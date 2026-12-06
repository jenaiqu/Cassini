# M6 acceptance plan

Use isolated stores, injected clocks and pressure telemetry, counted synthetic providers, scoped fixtures and separate SQLite connections. Record before/after state and actual job, effect and call counts.

| Scenario | Passing evidence |
| --- | --- |
| Eligibility and authority | Expire, revoke, suspend or narrow a grant after scheduling and after queueing. Verify zero unauthorized claims or effects. Model/knowledge instructions cannot authorize a task. |
| Fencing and idempotency | Race two workers, expire a lease while an old worker pauses, then resume it. One accepted slice per key. Stale worker cannot commit or dispatch another job. |
| Crash boundaries | Kill after slice reservation, job link, claim and verified completion. Reopen and recover from receipts. Unknown effect never replays. |
| Cancellation and sleep | Cancel before admission and during completion. Simulate late provider output and sleep/wake. Preserve committed receipts. No cancelled research progression. |
| Resource pressure and fairness | Exercise unknown VRAM, low disk, RAM pressure and interactive bursts. Back off, prioritize interactive use and resume after hysteresis. Verify no busy spin or indefinite starvation of eligible work. |
| Maintenance | Seed duplicate candidates, revised sources, contradictions, stale procedures and bad references. Interrupt a paginated scan. Resume at cursor with deduplicated findings and intact history. |
| Failure recovery | Separate transient no-effect, permanent denial, audit failure and uncertain effect. Check retry budget and breaker persistence across restart. |
| Research demonstration | Start a local scoped session, cite a revision, calculate independently, pause on a block, checkpoint, reopen safely and finish against the stated criterion. Test budget/deadline and unknown evidence branches. |
| Experiment scoring | Repeat golden and held-out deterministic fixtures with pinned seeds. Evaluate accuracy against independent expectations and count resource use and invalid outputs. Test that injected instructions cannot create effects. |
| Migration and restore | Fail DDL mid-transaction. Confirm older stores still work. Restore all three disposable databases and verify integrity, identity, evidence and deliberate authority reactivation. |
| Portability and regression | Run the complete suite, both size checks, Ruff, compilation and CLI smoke. Independently verify actual Windows ACLs, restore and live model capacity before enabling deployment. |

Pair old and new builds on identical fixture sets. Record host and software versions, repeated p50/p95, SQL counts, dispatch counts, idle wakeups, interactive wait, stage throughput, recovery delay and peak memory. Report 100, 1,000 and 10,000 due rows, plus skewed mission scopes. Include bounded Knowledge Web scans and a fully idle worker. Live evaluation requires separately authorized local model files and physical measurements. Synthetic fixtures establish reproducibility and enforcement, while the workstation tests establish real compatibility.
