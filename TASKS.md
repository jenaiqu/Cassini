# Cassini task queue (milestone M0: foundations)

Statuses: WAITING (tests not written yet), READY, DONE, BLOCKED.
Only the architect moves a task from WAITING to READY, by adding its spec and tests.
The agent works READY tasks in order and may set DONE or BLOCKED.

Owner "architect" means Claude writes the code. The agent must not touch those tasks.

| ID  | Task                          | Status  | Owner     | Done when                                                                 |
|-----|-------------------------------|---------|-----------|---------------------------------------------------------------------------|
| T01 | Repo scaffold                 | DONE    | agent     | package imports, pytest runs, .gitignore and .env.example exist, size check works |
| T02 | Config loader                 | DONE    | agent     | roles map to ordered providers and models; keys read from env vars only   |
| T03 | Event log                     | DONE    | agent     | append-only SQLite log; typed events; full replay of a task from the log  |
| T04 | Usage ledger                  | DONE    | agent     | every model call recorded; totals queryable by provider and day           |
| T05 | Rate limiter                  | DONE    | agent     | enforces requests and tokens per minute per provider; clock is injectable |
| T06 | OpenAI-compatible provider    | DONE    | agent     | one adapter works for any compatible base URL; transport is mockable      |
| T07 | Gateway routing and fallback  | DONE    | agent     | role resolves to a provider; fails over on error or rate-limit response   |
| T08 | Permission broker             | DONE    | architect | four modes enforced in code; hard limits cannot be bypassed               |
| T09 | Spend guard                   | DONE    | architect | paid providers blocked unless the owner has authorized them               |
| T10 | Hardening (4 small fixes)     | DONE    | agent     | size-check skips, strict config keys, idempotent close, copied event data |
| T11 | Hardening round 2             | DONE    | agent     | tolerant usage parsing, pinned no-redirect, clearer transport errors, strict ledger inputs |
| T12 | Provider adapter hardening + smoke probe | DONE    | agent     | finish_reason and Retry-After carried; keyless local providers; tools/smoke.py probes one target |
| T13 | Gateway, limiter and ledger hardening    | DONE    | agent     | auth/model errors fail over; cooldowns; bookkeeping never loses a reply; ledger WAL + versioned |
| T14 | Local providers in config                                    | DONE    | agent     | keyless local servers, per-provider timeout, per-target context limit (needs config.py)                         |
| T15 | Brain store (M1 part 1)                  | DONE    | agent     | SqliteBrain: remember, get, list, count, update, forget; validation; secrets refused; safe file |
| T16 | Brain recall and context block (M1 part 2)| DONE   | agent     | FTS5 recall with scope, kinds, limits; budgeted, injection-safe context block; M1 acceptance |
| T17 | Brain hardening                          | DONE    | agent     | two brains on one file, bad paths, wider secret filter, query cap, oversized pinned notes |
| T18 | Hardening: dropped connections, 413/403, more secret shapes | DONE | agent     | adapter fails over on http.client errors; 413 fails over; 403 never cools down; brain refuses 3 more secret shapes |
| T19 | Permission broker hardening                                  | DONE | architect | every spelling of a hard limit is denied; unknown touches fail closed; empty touches unchanged (Codex copies files)   |
| T20 | Runtime contracts and lifecycle | DONE | agent | immutable records and runtime protocol |
| T21 | Persistent conversation state | DONE | agent | durable scoped history and interrupted state |
| T22 | Context management | DONE | agent | bounded context with intact mandatory messages |
| T23 | Second-brain integration | DONE | agent | scoped recall and explicit memory operations |
| T24 | Integrated intelligence runtime | DONE | agent | free-only lifecycle with visible failures |
| T25 | Permanent Quasar CLI | DONE | agent | documented terminal entry point |
| T26 | Runtime acceptance | DONE | agent | controlled end-to-end verification |
| T27 | Credential protection for outbound context | DONE | agent | known values excluded before provider dispatch; stored data preserved |
| T28 | Free-only smoke dispatch | DONE | agent | paid targets skipped before key lookup and probing |
| T29 | Direct loopback inference transport | DONE | agent | loopback bypasses proxies while remote routing and auth are preserved |
| T30 | Private new runtime storage | DONE | agent | new POSIX directories, databases and sidecars private; existing modes preserved |
| T31 | Bound HTTP response reads | DONE | agent | 8 MiB bound across both transport formats; oversized responses do not fail over |
| T32 | Count conversations with one header scan | DONE | agent | bounded status queries while preserving header validation |
| T33 | Stream pinned memory references | DONE | agent | scope, ordering and context budgets preserved without materializing all pins |

Task specs live in `specs/T<id>.md`, tests in `tests/test_T<id>.py`.
Frozen contracts live in `cassini/contracts.py`. `tests/test_contracts.py` and `tests/test_M0_acceptance.py` must always stay green.

## M3 knowledge and learning

The M3 assignment authorized implementation, new tests and grouped checkpoints for T34–T78. The acceptance record maps each package to its tests, measurements and operating limits. [M3 acceptance](docs/M3_ACCEPTANCE.md)

| Package | Task IDs | Status | Delivered capability |
| --- | --- | --- | --- |
| A | T34–T35 | DONE | Storage decision, public records and checked invariants |
| B | T36–T38 | DONE | Entities, typed relationships and additive migration |
| C | T39–T42 | DONE | Source snapshots, validation, revisions, supersession and contradictions |
| D | T43–T45 | DONE | Learning policy, acquisition receipts and bounded structured extraction |
| E | T46–T48 | DONE | Evidence checks, previewed consolidation and structural gap inspection |
| F | T49–T50 | DONE | Reusable procedures and recorded outcomes |
| G | T51–T54 | DONE | Bounded graph computation, structured search, deterministic queries and controlled synthesis |
| H | T55–T57 | DONE | Scoped context, prioritization and runtime integration |
| I | T58–T59 | DONE | Node identity, explicit selection and exchange validation |
| J | T60–T61 | DONE | Local-provider configuration and six-case offline evaluation |
| K | T62–T64 | DONE | Permanent CLI, diagnostics and recoverable processing errors |
| L | T65–T67 | DONE | Shared storage and gateway, batched lookups and lazy initialization |
| M | T68–T71 | DONE | Graph, runtime, persistence and recovery measurements through 100,000 entities |
| N | T72–T75 | DONE | Scoped disclosure, untrusted inputs, concurrency and failure isolation |
| O | T76–T78 | DONE | Integrated regressions, eight acceptance scenarios and final quality checks |

## M4 operational intelligence

| Package | Status | Checkpoint |
| --- | --- | --- |
| A–B | DONE | `bd6a9fa` · Contracts, capability registry and plan validation |
| C–E | DONE | `9e41b31` · Resolved authorization, durable jobs and private scratch creation |
| F–G | DONE | `2ef4491` · Hybrid planning and permanent CLI |
| H | DONE | `dd1f06d` · Authorization, recovery and audit regressions |
| I | DONE | Final M4 acceptance commit · Quality, performance and handoff |

See the [M4 acceptance report](docs/M4_ACCEPTANCE.md) for platform and deployment limits.

## Pre-M5 hardening and optimization

| Phase | Status | Checkpoint |
| --- | --- | --- |
| Baseline and review | DONE | `c4219f0` · 697 baseline tests passed |
| Security, integrity and recovery | DONE | `47932b0`, `5fcb175` |
| Profile-driven optimization | DONE | `47932b0`, `4228ece` |
| Platform and M5 readiness | DONE WITH LIMITATIONS | Final pre-M5 acceptance checkpoint |
| Integration and acceptance | DONE | Final pre-M5 acceptance checkpoint · 704 tests passed |

See [pre-M5 acceptance](docs/PRE_M5_ACCEPTANCE.md) for the pending Windows and live-model gates.

## M5 architecture pass

Design complete with owner decisions pending. Packages A–J are proposed for a separate milestone assignment. [M5 implementation plan](docs/M5_IMPLEMENTATION_PLAN.md)

## M5 implementation checkpoint

| Work packages | Status | Checkpoint |
| --- | --- | --- |
| A–C | Implemented for exact-scope foreground missions | `935f3a1`, `ea04e09` |
| D–H | Partially implemented | `935f3a1`, `ea04e09` |
| I–J | Verified foreground CLI and baseline regressions, extended acceptance pending | Final M5 checkpoint |

[M5 acceptance and remaining work](docs/M5_ACCEPTANCE.md)

## M5 completion pass

Packages A–J accepted for the documented local foreground scope. `2889f8d` adds evidence-driven discovery, adaptive revisions and owner-confirmed project decisions. The final documentation checkpoint records 726 passing tests and workstation gates. [M5 acceptance](docs/M5_ACCEPTANCE.md)

## Pre-M6 architecture

Design complete with deployment decisions pending. Packages A–J await a separate implementation assignment. [Implementation plan](docs/M6_IMPLEMENTATION_PLAN.md) · [Decision register](docs/M6_DECISIONS.md)

## M6 local implementation checkpoint

`60ad16c` and `d932602` implement and verify local fenced scheduling, startup policy, scoped diagnostics, and controlled experiment contracts. Full M6 acceptance remains open. [M6 acceptance](docs/M6_ACCEPTANCE.md)

## M6 completion campaign

`8cd7a02` and `ed279fa` extend local scheduling with native Linux startup, cross-process reservations, research checkpoints and recurring maintenance. Release acceptance remains open. [M6 acceptance](docs/M6_ACCEPTANCE.md)
