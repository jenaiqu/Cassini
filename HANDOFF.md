## Done

Verified clean local `main` at `0c7d037`, with 775 tests passed and 2 Windows tests skipped at the starting checkpoint.

- `93c173f` connects M5 gap discovery to transactional research startup and adds a verified M4 receipt report. It adds recurring maintenance checks for contradictions and stale references, with cursor rollback and persistent bounded recovery.
- `058b787` adds Windows acceptance tests for disposable registry state, SQLite process-death recovery, private restores, sidecars and effective access. It rejects partial Windows CPU readings and checks telemetry freshness after acquiring the writer transaction.
- This documentation checkpoint records the final campaign disposition. The local working tree is clean.

[Acceptance](docs/M6_ACCEPTANCE.md) · [Performance](docs/M6_PERFORMANCE.md) · [Workstation procedure](docs/M6_OPERATIONS.md#final-campaign-commands)

## Blocked

No native Windows tests ran. Production Windows owner consent, filesystem enforcement, sign-in behavior and worker execution remain gated. Native restore and reservation recovery, effective access under a second account and live 6B+ evaluation remain open. Discovery uses approved local evidence. Broader autonomous research and external acquisition remain outside the verified scope.

## Test result

```text
775 passed, 2 skipped in 23.35s
780 passed, 6 skipped in 23.82s
All checks passed!
```

The final run included migration, concurrency, authorization, recovery and restore regressions. Ruff, both size checks, compilation, disposable CLI smoke and diff checks passed. All 97 protected baseline files matched byte for byte.

## Deviations

Windows tests were prepared for a disposable native host. Linux exercised the existing Windows mocks and the portable SQLite restore drill. The Windows access probe does not provision ACLs. End-to-end Windows worker and sign-in validation require the existing deployment gates to be resolved. Paired benchmarks measure local synthetic workloads with zero provider calls.

## Questions for the architect

Run the documented Windows procedure on a disposable host and review Windows ACL, owner and process-lock evidence before enabling the worker. Then schedule the approved live 6B+ evaluation. Stage 3 remains disabled and M7 was not started.

**M6 PARTIALLY COMPLETED — REMAINING WORK DOCUMENTED**
