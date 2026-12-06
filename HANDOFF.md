## Done

Implemented M4 A–I on local main from `ba474ab`. T01–T78 remain the accepted implementation baseline.

| Package | Checkpoint | Accepted work |
| --- | --- | --- |
| A–B | `bd6a9fa` | Typed contracts, fixed capability registry and bounded plan parser |
| C–E | `9e41b31` | Resolved effects, owner approval, durable scoped job state and private scratch adapter |
| F–G | `2ef4491` | Explicit planning and staging, service and permanent CLI |
| H | `dd1f06d` | Terminal, crash recovery, migration, audit and negative authorization tests |
| I | Final M4 acceptance commit | Paired benchmark, regression and operator handoff |

[M4 acceptance](docs/M4_ACCEPTANCE.md) · [CLI guide](docs/M4_OPERATIONS.md) · [Performance](docs/M4_PERFORMANCE.md)

## Blocked

Scratch remains gated to verified private POSIX storage. Windows ACL and workstation restore validation and real local-model evaluation are pending. External tools, remote clients, paid inference and autonomous objectives are deferred.

## Test result

```text
697 passed in 18.33s
All checks passed!
```

Both size checks, Python compilation, eight CLI smoke checks and six synthetic M3 evaluation cases passed. Frozen contracts, architect-owned permission and spend code, existing tests and existing specs match baseline bytes. Benchmarks used disposable SQLite stores and fake providers. No external inference was invoked.

## Deviations

Each enabled operation has one foreground attempt. Reconciliation uses the same SQLite writer lock as verification and completion to prove whether an enabled effect committed. A fresh request and approval are required after confirmed nonexecution. This relies on all enabled writes sharing the database transaction. Scratch approval also binds to the database file identity, so grants in a separately restored copy cannot authorize writes.

## Questions for the architect

No unresolved decision blocks the implemented local capabilities. Preserve the measurement fixtures for the separately commissioned post-M4 hardening pass. Validate Windows storage ownership, privacy and restore before enabling writes on that platform.
