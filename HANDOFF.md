## Done

Advanced M6 from clean local main at `ad5274f`. Checkpoint `8cd7a02` adds Linux per-user startup, POSIX resource reservations, recurring diagnostics and resumable research over existing objectives. `ed279fa` hardens native startup path and conflict checks. The final documentation checkpoint records acceptance evidence and remaining gates.

[Acceptance](docs/M6_ACCEPTANCE.md) · [Performance](docs/M6_PERFORMANCE.md) · [Operations](docs/M6_OPERATIONS.md) · [Authority matrix](docs/M6_DECISIONS.md)

## Blocked

Full M6 release acceptance remains open. Windows native startup, private storage and restore and live 6B+ evaluation need the target workstation. Broader resource telemetry, diagnostic breadth, autonomous recovery policies and evaluation remain incomplete. Stage 3 needs separate authorization and verified isolation.

## Test result

```text
747 passed in 20.90s
All checks passed!
```

Both size checks, compilation, CLI smoke, six synthetic evaluation cases and 93 protected baseline comparisons passed. Tests exercised isolated native registration, cross-process lock cleanup, maintenance across restart and transactional stale-evidence replacement within a research session.

## Deviations

Reservations use POSIX kernel locks for one private data directory. Linux XDG is the verified native registration adapter. Research checkpoints link M4 receipts and reuse existing M5 graphs. Continuous scans use exact approved evidence resources. The measured deterministic worker uses zero provider calls.

## Questions for the architect

Complete outstanding M6 gates before release. Stage 3 and M7 remain separately commissioned.
