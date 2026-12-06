# M3 knowledge and learning acceptance

M3 completed work packages A–O from the accepted M2 checkpoint `5d09aed` on local `main`. The implementation is at `ce88dba` and the final integrated scenarios are at `5a2d326`. The documentation checkpoint is titled `checkpoint: T78 Record M3 acceptance, measurements and handoff`. Quasar can retain a sourced claim, inspect its evidence and rivals, correct it across restarts and use selected knowledge in an ordinary conversation. All measurements and demonstrations used synthetic inputs.

## Work packages and checkpoints

| Package | Tasks | Delivered and verified |
| --- | --- | --- |
| A | T34–T35 | Storage, transactions, scopes and public records. Decision at `14d8e94`, invariants at `97a2ca1`. |
| B | T36–T38 | Eight entity kinds, eight relation kinds and migration in the existing brain database. Interrupted migration rolls back. `97a2ca1`, `ce88dba`. |
| C | T39–T42 | Source snapshots, separate status and lifecycle, correction and conflict resolution. Earlier evidence and disagreements remain inspectable. `97a2ca1`, `ce88dba`. |
| D | T43–T45 | Per-project policy, durable acquisition and checked extraction from documents or completed turns. `7ec855b`, `4a9654d`. |
| E | T46–T48 | Sourced validation, similarity suggestions, dry-run consolidation, detection of missing evidence, conflicts and prerequisites. `97a2ca1`, `7ec855b`, `4a9654d`, `ce88dba`. |
| F | T49–T50 | Success and failure with conditions, lessons, proposed procedures and reviewed corrections. `7ec855b`. |
| G | T51–T54 | Bounded typed traversal, scoped FTS, inspectable deterministic answers and controlled model synthesis. `97a2ca1`, `4a9654d`, `ce88dba`. |
| H | T55–T57 | Bounded, evidence-aware references integrated into existing request assembly and gateway accounting. `4a9654d`, `ce88dba`. |
| I | T58–T59 | Stable local node identity, selective versioned export and read-only exchange validation. `97a2ca1`, `f088841`, `ce88dba`. |
| J | T60–T61 | Keyless local-backend configuration and scored offline harness with six cases. `f088841`. Live target hardware remains unverified. |
| K | T62–T64 | JSON CLI for operations, project-scoped aggregate diagnostics, safe error handling and extraction-job inspection. `f088841`, `ce88dba`. |
| L | T65–T67 | Lazy imports, indexed FTS joins, batched context reads, explicit work bounds and single-gateway integration. `ce88dba`. |
| M | T68–T71 | Reproducible 100–100,000 entity datasets, matched M2/M3 runtime benchmarks, restart/queue/storage measurements. `ce88dba`. |
| N | T72–T75 | Credential screening, private/project boundaries, untrusted content, stale writes, interrupted processes and isolated failures. `ce88dba`, `5a2d326`. |
| O | T76–T78 | Forty new tests, integrated acceptance scenarios, independent frozen-byte comparison, CLI and quality checks. `5a2d326` and final documentation checkpoint. |

## End-to-end demonstrations

The tests use real temporary SQLite databases, commit transactions, call the public runtime or CLI and reopen stores. The controlled provider replaces only inference. The recovery test terminates a child process during a transaction.

| Scenario | Evidence |
| --- | --- |
| A · Acquisition | Approved a pending factual proposal, attached separately verified experimental evidence and retrieved its supported status and source after reopening. [Acceptance tests](../tests/test_m3_acceptance.py) |
| B · Contradictory evidence | Two experiments produced opposing switch readings. Both claims, evidence IDs, conditions and the unresolved contradiction survived restart. [Acceptance tests](../tests/test_m3_acceptance.py) |
| C · Revision | Recorded the explanation for the disagreement, narrowed one claim and retrieved both the new revision and the historical evidence and resolution. Revising an evidence source also invalidated current standing. [Acceptance](../tests/test_m3_acceptance.py) · [Recovery](../tests/test_m3_recovery_security.py) |
| D · Procedure | Recorded success under stated conditions, reviewed and validated a procedure, recorded a later failure and updated its preconditions while retaining its original version. [Learning tests](../tests/test_m3_learning.py) |
| E · Hybrid operation | Read evidence, gaps and conflicts with zero calls. Submitted a synthesis request using those references, checked its budget, inspected the actual request and verified one provider/ledger call. [Runtime tests](../tests/test_m3_runtime.py) |
| F · Privacy | Checked two projects, private neighbors and hidden conflicts, rotated synthetic credentials and a credential-shaped job ID. Protected content stayed out of outbound requests or accounting. [Runtime](../tests/test_m3_runtime.py) · [Recovery](../tests/test_m3_recovery_security.py) · [Metadata](../tests/test_m3_acceptance.py) |
| G · Recovery | Killed an acquisition mid-write. A prior proposal remained pending, partial writes disappeared, integrity checks passed and review succeeded after restart. Interrupted extraction retained its started receipt and blocked redispatch. [Recovery tests](../tests/test_m3_recovery_security.py) |
| H · Federation readiness | Exported selected records after restarting the source node. Only selected shareable records and their eligible edges appeared. A separate installation validated the document without acquiring any records. [Exchange tests](../tests/test_m3_cli_exchange.py) |

## Validation

- Baseline on `5d09aed` was `633 passed in 13.35s`. Final output was **673 passed in 15.05s**. The full suite includes the contracts, all earlier milestones and the M3 regressions.
- Ruff, both size checks, Python compilation and whitespace checks passed. Offline subprocess CLI smoke covered help, version, models, status, diagnostics, conversations, scoped creation, acquisition, search, history, similarity, edge history, export, validation and structured processing.
- All 38 existing test files, 34 existing spec files, three frozen contracts and the two architect-owned security modules compared byte-for-byte equal to `5d09aed`. [Frozen contract tests](../tests/test_contracts.py)
- Recovery tests cover an M2-to-web migration failure, an upgrade from web schema 1 to 2 rolled back during view creation, unsupported future schema rejection, concurrent duplicate creation and competing revisions. A separate SQLite backup/restore check recovered the original node ID, a legacy pinned note, a scoped claim and a pending proposal. SQLite integrity and foreign-key checks passed on the restored snapshot.
- All six controlled evaluation cases passed with five chat calls and one extraction call. No live backend, real credentials or production data were used. [Local-model evaluation](M3_LOCAL_MODEL.md)

## Performance and operating limits

Matched M2 ordinary, M3 ordinary and M3 grounded median turn times were **4.36, 4.75 and 6.13 ms**. Each made exactly 200 provider calls for 200 measured turns. At 10,000 entities, assembling context for three hits fell from **2.10 to 0.66 ms** and from **17 to 2 SELECTs**. At 100,000 entities, selective context took **0.93 ms** median and common-term FTS took **190.45 ms**. Data, limits, tail results, environment and reproduction commands are in the [performance report](M3_PERFORMANCE.md).

| Boundary | M3 behavior and follow-up |
| --- | --- |
| Privacy | Local operator access is trusted. Exact project scoping and visibility govern Knowledge Web operations. Legacy memory retains its earlier unfiltered no-project behavior. Backups require the owner's file protections. Screening covers configured values and recognized credential patterns. |
| Knowledge quality | An operator supplies provenance categories and judges evidence. The system verifies references and records reasons. Lexical candidates require review. Automatic natural-language contradiction detection, general proof and autonomous research remain deferred. |
| Reliability | Started extraction receipts can have an unknown provider outcome after a crash. Reuse of that ID cannot redispatch. Cross-store atomicity and an exactly-once remote execution guarantee are outside the implementation. |
| Scale | Broad token matches still require ranking many rows. Conservative traversal and dependency limits can reject a large legitimate query. Standalone context estimates use characters and runtime token budgeting remains approximate. |
| Portability | New POSIX storage protections passed the existing suite. Target Windows ACLs, physical backup/restore, GPU fit and live llama.cpp/Ollama behavior require checks on the owner's hardware. |
| Federation | Selected export and read-only validation are implemented. Import, trust negotiation, synchronization and distribution remain deferred. The logical node identifier conveys origin only. |

Before M4, exercise restoration and ACLs on the target OS, run the documented evaluation with an owner-authorized local backend and record its real quality, latency and memory use. Define how resolved tool arguments and paid requests would be authorized before introducing those capabilities. M3 introduced no new runtime dependency or external service.
