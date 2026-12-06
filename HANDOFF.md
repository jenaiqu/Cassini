## Done

Implemented the local foreground M5 foundation from `0a962c8`. Checkpoint `935f3a1` adds missions, explicit local approval, standing grants, objective graphs, scoped results and M4 execution enforcement. `ea04e09` extends it with scoped draft adoption, deduplicated decomposition, origin-grant lineage, schema 2, CLI and benchmark tooling. The final checkpoint records additional admission audit rollback and duplicated-workload regressions.

[Acceptance and scope](docs/M5_ACCEPTANCE.md) · [CLI](docs/M5_OPERATIONS.md) · [Performance](docs/M5_PERFORMANCE.md)

## Blocked

Full M5 acceptance remains open. Research-driven objective discovery and automatic replanning, project decision history, expanded fault fixtures and near-limit benchmarking remain incomplete. Production grant issuance on Windows and live 6B-or-larger testing require target validation. M6 remains deferred.

## Test result

```text
712 passed in 19.60s
All checks passed!
```

Both size checks, compilation, synthetic evaluation and real disposable POSIX terminal smoke passed. Original tests, specs and frozen contracts match the M5 architecture checkpoint.

## Deviations

The initial foreground capability scope uses exact, owner-approved arithmetic inputs and evidence IDs. One mission job may be in flight, with one new admission per UTC-second bucket. Graph capacity controls interactive work independently of grant spending or action counts.

## Questions for the architect

No owner decision blocks the verified foreground local subset. Complete the remaining M5 integration gates before advancing to M6.
