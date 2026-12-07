## Done

Continued M6 from clean local `main` at `6439770`.

- `7e2a105` bounds automatic SQLite contention recovery, persists backoff and escalates after exhaustion. Admission rechecks authority, and unresolved effects remain subject to M4 reconciliation.
- `1fb312f` requires fresh CPU, available RAM and free disk telemetry before background admission.
- `f4fb1b4` adds scoped broken-reference, duplicate and provenance findings to the existing maintenance cursor. Tests verify findings survive reopening and original evidence is preserved.

The final Git commit is this documentation checkpoint, `checkpoint: M6 Record lightweight pass verification and release gates`, on local `main`. Implementation checkpoints are listed above. Working tree clean after the documentation checkpoint.

[Acceptance](docs/M6_ACCEPTANCE.md) · [Operations](docs/M6_OPERATIONS.md) · [Authority matrix](docs/M6_DECISIONS.md)

## Blocked

Windows native startup, ACLs and restore require validation on the target workstation. Live 6B+ evaluation, broader research and operational integration, and comprehensive diagnostics remain open. Stage 3 remains disabled pending separate authorization and demonstrated isolation.

## Test result

```text
37 passed in 2.95s
763 passed in 25.97s
All checks passed!
```

Focused M6 tests, one full regression run, Ruff, both size checks, compilation and `git diff --check` passed. All 94 protected baseline files matched byte for byte, including the frozen contracts, existing tests and specs.

## Deviations

Recovery covers confirmed SQLite contention. Previously stored schedules retain their original budget. CPU and RAM use Linux procfs, and missing or stale values defer background work. GPU utilization remains unmeasured. Duplicate checks compare only approved targets, and relationship checks sample a bounded set of references at the current revision.

## Questions for the architect

Recommended next task is Windows workstation validation of owner-controlled startup, ACLs and restore. Follow with native telemetry tests. M7 remains separately commissioned.

**M6 PARTIALLY COMPLETED — REMAINING WORK DOCUMENTED**
