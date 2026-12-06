## Done

Prepared the pre-M4 design package from clean local main at `fa478a4`. T01–T78 remain the completed implementation baseline. This design-only checkpoint is titled `Document pre-M4 operational architecture and acceptance gates`. The previous implementation handoff is retained at `git show fa478a4:HANDOFF.md`.

- [Operational architecture](docs/PRE_M4_ARCHITECTURE.md) specifies hybrid reasoning, resolved effects and approvals, jobs and recovery, verification, financial reservations and the shared client boundary.
- [Implementation plan and decision register](docs/M4_IMPLEMENTATION_PLAN.md) assigns nine packages, dependencies and rollout gates.
- [Acceptance plan](docs/PRE_M4_ACCEPTANCE_PLAN.md) specifies A–N end-to-end cases, defensive security and financial tests, Windows restoration, local-model evaluation and performance measurements.

## Blocked

The design supports a separately authorized start on additive contracts and read-only capabilities. The first write scope and trusted local approval principal need owner selection. Windows effective ACLs and restore, live-model quality, actual VRAM use and target performance await the workstation. Actual paid activation, external file/process actions and remote access remain deferred.

## Test result

```text
673 passed in 15.54s
All checks passed!
```

Both size checks and Python compilation passed. Offline CLI help, version, status, diagnostics and project-scoped knowledge diagnostics passed in a disposable directory. All six controlled model-evaluation cases passed with six synthetic calls. Production modules, frozen contracts, tests, specs, tools and dependency configuration match the accepted baseline. This pass made no external inference call, installed no dependency and performed no remote deployment.

## Deviations

The proposed first consequential adapter creates a private SQLite scratch artifact. This design choice allows verification and completion in one transaction. Enabling a real write requires a later implementation assignment and owner selection. Job tables would share conversations.db while staying outside its existing conversation event stream.

## Questions for the architect

For the first consequential operation, approve a specific write scope and identify who may issue a single-use local approval. The recommendations, alternatives and consequences of deferral are in the decision register. Read-only foundations can proceed independently after implementation is commissioned.
