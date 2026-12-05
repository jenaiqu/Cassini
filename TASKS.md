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
