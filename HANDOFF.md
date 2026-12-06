## Done

Implemented the local M6 checkpoint from `1911e4f`. `60ad16c` adds opt-in launcher policy, fenced scheduling over M4/M5, local diagnostic scans and experiment specifications with receipt verification. `d932602` adds foreground priority within a shared runtime. The closing checkpoint records owner decisions, benchmark results and remaining release gates.

[Acceptance](docs/M6_ACCEPTANCE.md) · [Operations](docs/M6_OPERATIONS.md) · [Decision register and authority matrix](docs/M6_DECISIONS.md)

## Blocked

M6 release acceptance remains open. Native startup registration, cross-process resource coordination, continuous maintenance, and richer research and recovery orchestration remain incomplete. Windows ACL and restore acceptance and live 6B-or-larger evaluation require the target platform. Stage 3 software execution requires separate owner authorization and isolation verification.

## Test result

```text
740 passed in 21.86s
All checks passed!
```

Both size checks, compilation, CLI smoke, six synthetic M3 cases and protected baseline comparisons passed. Measured local status, empty tick and deterministic verified work with zero provider calls.

## Deviations

A schedule covers one existing eligible mission child with a bounded duration. Profiles set polling cadence with a fixed disk floor. The automatic launcher flag respects durable local owner consent. Native host boot integration remains open. An experiment evaluates an existing verified M4 receipt and exposes no new execution adapter.

## Questions for the architect

Validate Windows ownership, restore and startup on the deployment target. Complete the remaining M6 integration gates before commissioning M7.
