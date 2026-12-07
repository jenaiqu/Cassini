## Done

Continued on local `main` from `2d6b2c6`. Implementation checkpoint `22e58f2` adds Windows CPU and memory readers, a per-user startup registry adapter, read-only ACL diagnostics and disposable three-store recovery tests. The pass also fixes a directional maintenance gap for references to nonexistent future revisions. The final commit is this documentation checkpoint. The working tree is clean.

[Acceptance](docs/M6_ACCEPTANCE.md) · [Workstation procedure](docs/M6_OPERATIONS.md#windows-workstation-acceptance)

## Blocked

This environment was Linux. Zero Windows integration tests ran. Actual startup registration, local Windows owner confirmation, effective ACL and inheritance checks, protected restore and Windows worker termination and reservation cleanup are pending. The existing Windows privacy and owner-consent gates remain enforced. Stage 3 remains disabled.

## Test result

```text
49 passed, 2 skipped in 4.96s
775 passed, 2 skipped in 28.28s
All checks passed!
```

The skipped tests require native Windows kernel telemetry and ACL calls. Both size checks, compilation, disposable CLI smoke and diff checks passed. All 95 protected baseline files matched byte for byte, including frozen contracts and existing tests and specs.

## Deviations

Registry changes were exercised only through an in-memory fake. The ACL diagnostic inspects explicit paths and does not provision or alter their ACLs. The backup and restore workflow exists in disposable test fixtures. Linux storage checks establish neither Windows protection nor Windows worker recovery.

## Questions for the architect

Use a disposable Windows account to verify the startup and console trust boundary, inspect effective access from a second account, and drill three-store restore and worker termination before provisioning production startup or removing existing gates. Live 6B+ evaluation remains open.

**M6 PARTIALLY COMPLETED — REMAINING WORK DOCUMENTED**
