## Done

Completed the pre-M5 hardening and optimization pass on local main from `c4219f0`. M4 remains the current operational milestone. The final documentation checkpoint is titled `checkpoint: pre-M5 Record acceptance and workstation gates`.

| Checkpoint | Scope |
| --- | --- |
| `47932b0` | Scratch sidecar and preview checks, cancellable pending planning receipts and batched conversation listing |
| `5fcb175` | Atomic admission of planned jobs and links, reader-only schema reopen and contention coverage |
| `4228ece` | Deferred runtime imports, bounded Knowledge Web sort projection and paired benchmark fixtures |

[Hardening and M5 readiness contract](docs/PRE_M5_HARDENING.md) · [Performance](docs/PRE_M5_PERFORMANCE.md) · [Acceptance](docs/PRE_M5_ACCEPTANCE.md)

## Blocked

Windows scratch enablement awaits a verified Windows local-owner, ACL and terminal boundary. Windows restore and real 6B-or-larger local inference require the intended workstation. Broad FTS remains workload dependent. Ordinary-turn medians were higher in the two Cloud comparisons, so repeat paired tests on stable target storage before attributing the difference to the runtime.

## Test result

```text
704 passed in 24.02s
All checks passed!
```

Both size checks, compilation, nine offline CLI checks and six synthetic evaluation cases passed. All 89 selected baseline files match byte-for-byte, including the frozen contracts, existing tests and specs, permission broker and spend guard. A coordinated three-store restore verified continuity, identities, persistent records, referential integrity and SQLite integrity.

## Deviations

No schema bump was needed. The Knowledge Web change retains a bounded ranking projection for broad requests and the existing status-filtered query. Timing on the same 100,000-record database showed a small selective lookup cost and an improvement for the measured broad two-term query. Scratch approval stays gated to the local private POSIX store.

## Questions for the architect

No decision blocks the current local features. Before implementing M5, use the documented mission-authority ancestry and stable operational identities. Complete workstation privacy, restoration and live-model validation before deployment.
