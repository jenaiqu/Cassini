# Quasar post-M2 architecture review

## Executive summary

Keep the synchronous runtime, provider interface, explicit memory and three SQLite stores. A warm turn made one provider call and three independent commits. Recent history cost stayed flat from 100 to 1,000 turns. At 10,000 memories, broad FTS queries and a large pin set became measurable. Status also reads one header per conversation.

Four privacy or authorization findings take precedence over tuning. Saved memory and history each sent a configured synthetic credential to a different fake provider. The standard HTTP opener inherits proxy settings on the loopback path. A declared-paid target reached the mocked probe through the legacy smoke command. Fresh Unix SQLite files were readable by mode if the path is traversable. No real credential, external transmission, charge or actual account exposure was observed. See conditions, evidence and remedies in [Optimization plan](OPTIMIZATION_PLAN.md).

## Verified baseline

- Local `main` at `c05f345569ce4022709852b0e89d5fb75dd74135`, clean at entry. `TASKS.md` records T01–T26 as DONE. M0 and M1 were accepted. The existing handoff records **M2 INTELLIGENCE RUNTIME ACCEPTED WITH DOCUMENTED LIMITATIONS**.
- M2 checkpoints were T20 `a675e7c`, T21 `50484fb`, T22 `0f22609`, T23 `32bf41d`, T24 `da6341c`, T25 `e08e02d` and T26 `01fc5da`.
- The full suite returned **601 passed in 12.52s**. Ruff, both size checks, compilation and CLI help/version passed. See [Performance baseline](PERFORMANCE_BASELINE.md).
- Final tracked state is unchanged. The three review documents are the only nonignored additions. Contracts are byte-identical to HEAD. Test fixtures and benchmarks used temporary data paths. No production database or credential file was accessed. No dependencies, remote changes, or M3 work were introduced.

## Inventory and disposition

| Component | Responsibility, dependencies and callers | State and approximate cost | Coverage, disposition and relevance |
| --- | --- | --- | --- |
| Configuration · `config.py` | Validates TOML endpoints, targets and limits. Resolves an environment variable by name. CLI and smoke load it. Runtime, Gateway and RateLimiter use parsed settings. | Read-only file and process mappings. One pass over providers and targets per load. | T02/T14. **KEEP**. Separates provider choice and credentials from persistent data. |
| Model contract and adapter · `contracts.py`, `openai_provider.py` | Protocol accepts normalized messages and returns text and usage. Adapter serializes HTTP, applies timeout, blocks redirects and maps errors. Quasar constructs it and Gateway calls it. | Holds URL, timeout and key in memory. Per-call JSON cost grows with payload. Response reads lack an application byte cap. | Contract hash, T06/T11/T12/T14/T18/T26. **OPTIMIZE** response resource bounds after correcting the proxy path. Keep the protocol for provider replacement. |
| Gateway · `gateway.py` | Orders targets, gates on rate/context/spend, fails over and records attempts. Uses Config, Provider, RateLimiter, SpendGuard and UsageLedger. Runtime submits the request. | Small in-process lists and counters. One estimate per request, one pass over attempted targets. | T07/T11–T14/T18/T26. **KEEP**. Its routing and accounting boundary supports model substitution. |
| Rate limiter · `ratelimit.py` | Rolling request/token quotas and cooldowns for Gateway with injectable monotonic time. | In-process queues. Expires old entries and computes delay. Restart resets state. | T05/T13/T14. **KEEP**. Persistent or distributed quotas require an explicit extension. |
| Spend guard · `spend.py` | Decides whether spend is allowed and tracks recorded cost for Gateway. | In-memory totals and caps. No DB or provider calls. | T09/T13 and infrastructure regressions. **KEEP**. M2 strips paid targets before construction. Post-call charging cannot authorize paid inference. |
| Usage ledger · `ledger.py` | Append-only use, failure and cost accounting. Gateway writes. Runtime owns it. | Dedicated WAL SQLite DB with version marker. One transaction per recorded call. Aggregates can scan. | T04/T11/T13/T26. **KEEP** a content-free record for audit and financial controls. |
| Event log · `eventlog.py` | Append-only events, first, replay and task list. ConversationStore calls it. | SQLite, append triggers and unique `(task_id, seq)` index. Appends clone JSON payload. Indexed tail. Grouped listing scans events. | T03/T10/T21. **KEEP** audit and recovery ordering. |
| Brain and validation · `brain.py`, `brain_rules.py`, `brain_contracts.py` | Explicit CRUD, deduplication, project scope, source and tags, validation, SQLite FTS and bounded reference rendering. CLI and runtime call it. | WAL SQLite DB and FTS index synchronized by triggers. A write transaction per edit. Rare queries stayed below 0.1 ms median through 10k. Broad ranking and pin materialization grow. | Frozen brain hash, T15–T18, M1, T23/T26. **OPTIMIZE** the pin path. Keep explicit and deterministic memory. |
| Conversation persistence · `conversations.py` | Versioned headers, request/outcome pairing and bounded replay over EventLog. Used by Quasar and CLI. | A header plus two events per completed turn. Replay fetches at most twice the requested limit. Listing fetches one header per conversation. | T21/T24/T26. **OPTIMIZE** status counting while preserving validated listing. |
| Runtime contracts · `runtime_contracts.py` | Immutable records and a synchronous runtime protocol. Depends on ModelResponse, used by runtime, context, store and CLI. | Value objects. | T20/T26. **KEEP** a client-independent boundary. |
| Context and memory bridge · `runtime_context.py`, `runtime_memory.py` | Keeps mandatory messages intact and selects complete recent turns and scoped memory. Uses gateway's estimator and the Brain protocol. | Transient messages and timings. Default 20 recent turns and up to 1,000 memory characters. Repeated small-window estimates. | T22/T23/T26. **KEEP**. Its measured cost is small. It is an appropriate place to enforce outbound context rules. |
| Runtime · `runtime.py` | Owns the stores and free routing. Validates, records the request, calls inference and exposes output and failure states. | ExitStack owns three connections. In-process lock serializes submits. Holds active credentials in memory. Opens all stores eagerly. | T20/T24/T26. **SIMPLIFY** duplicate internal header reads after privacy/reliability work. Preserve sequencing and warnings. |
| CLI · `__main__.py`, `cli.py` | Permanent command interface using argparse and the runtime. No independent inference or memory pipeline. | One process per invocation. Help imports runtime and adapter modules. Several admin commands open all stores. | T25/T26 and offline call count. **DEFER** startup refactoring until required stores per command are explicit. |
| Diagnostic tools · `tools/check_size.py`, `tools/smoke.py` | Size checks Python source ASTs. Smoke tests adapter connectivity by sending a short completion. | No tool persistence. Smoke calls the adapter directly for each selected unique target. | T01/T14. **KEEP** size check and free connectivity testing. Correct the smoke entry point's paid-target authorization. |
| Persistence ownership · `runtime.py`, `eventlog.py`, `brain.py`, `ledger.py` | Each store implements setup, errors and close. ExitStack coordinates lifetime. There is no shared helper module. | Separate transaction scope. EventLog uses SQLite's default journal. Brain and ledger use WAL. | T03/T10/T13/T15/T21/T26. **KEEP** distinct recovery and audit semantics. |

**MERGE and SCRAP** have no supported candidates. The two-field and header-aware transports repeat HTTP mechanics. Their compatibility shapes are covered, and any consolidation must preserve both. EventLog and UsageLedger share append and close patterns but record different information. Memory is explicitly authored knowledge, separate from dialogue. Its FTS index and deduplication key serve distinct queries. The ledger stores model, role, usage, outcome status and correlation ID without prompt text.

## Dependency and interaction flow

```text
python -m cassini → CLI → Config and Quasar
Quasar → ConversationStore → EventLog → conversations.db
       → SqliteBrain → brain_rules + brain_contracts → brain.db
       → runtime_memory + runtime_context → provider-neutral request
       → Gateway → RateLimiter + SpendGuard
                 → Provider protocol → OpenAI-compatible adapter
                 → UsageLedger → usage.db
PermissionBroker → permission contracts, outside M2 execution
tools/smoke.py → Config + adapter directly
```

1. CLI builds an Interaction. Quasar validates fields and current-input credentials, resolves project scope and creates or loads a versioned header.
2. On resume, Quasar reads the header and a bounded event tail. It commits the request before inference. A new conversation gets a separate header commit.
3. Runtime requires an eligible free role and viable estimated capacity. It skips memory below the reference-header budget. Otherwise it reads pins and FTS matches. It adds complete recent turns and reference memory within budget while keeping mandatory content.
4. Gateway estimates final size, checks targets and quota, then dispatches. Eligible failures may advance to the next target. A remote attempt could have executed before a transport failure. M2 does not auto-replay an interrupted turn.
5. Gateway records each attempt. Quasar validates reply text, redacts configured values in response text and finish reason, and appends the outcome. It returns a usable reply and a warning if the outcome write fails. A failed request write prevents provider dispatch.

The dependencies are acyclic. Context imports a pure estimator from Gateway, drawing in unrelated dependencies at import time. Quasar repeats project normalization. On resume, three header reads come from `_start`, `history` and `start`. Repeated context estimates and JSON snapshot cloning were visible in source, but neither showed enough cost to justify a rewrite. New conversations skip replay. Even empty relevant recall may require a pin check and FTS lookup. Seven tested administrative CLI paths made zero model calls with a configured fake provider. The smoke probe explicitly requests inference and is separate from those paths.

## Persistence, isolation and failure behavior

- The request must survive interruption before inference. A ledger record may exist even if the outcome cannot be saved. Separate flags expose these results. Consolidating commits would remove the durable pre-call checkpoint or hold a transaction across inference. Tests cover controlled interruption, reopen and explicit resubmission.
- The indexed tail scales with its window. Status groups all events and then fetches headers. Pin lookup scans and sorts before rendering. FTS does indexed matching, BM25 ranking and tie-break sorting. The ledger scans for sums. Free-only hot turns do not aggregate it.
- Brain and ledger reject future schema versions. Conversation headers carry a format version. ExitStack closes already acquired resources in reverse order. EventLog enforces SQLite creating-thread affinity. A future API needs a connection-owning worker or a tested change in the threading contract.
- Named projects retrieve their records plus global ones. Resuming uses the conversation's persisted project, rejects an explicitly different scope and uses that conversation's events. Unscoped recall deliberately includes all projects under the Brain contract. This is a single-owner product scope. Reference labeling and text-only output provide explicit behavior without proving real-model injection resistance.
- Storage changes require SQLite-consistent backups and restore verification for all three databases and configuration. Account for WAL state where applicable. Restore should validate Brain FTS and scope, conversation versioning and incomplete turns, and ledger totals and correlation IDs. No restore drill or migration was performed.
- Existing limitations apply. Paid inference needs strict pre-call financial authorization. Tool execution requires enforcement over resolved arguments and effects. Automatic learning needs explicit eligibility for trusted memory. Token estimates are approximate. Retrying an incomplete interaction is a new submission. Real inference remains unverified. Windows ACLs, network filesystems and power-loss durability were outside the measured scope.

## Future readiness

| Capability | Readiness | Basis |
| --- | --- | --- |
| Persistent intelligence runtime, permanent CLI, local/cloud text-provider interchange | **READY** | Existing lifecycle and contracts support the tested workload. Correct privacy and authorization findings before wider use. |
| Local-first Prism and stable local API | **EXTENSION REQUIRED** | Both can share Quasar. Thread ownership, local authentication, lifecycle and API stability need an explicit design. |
| Authorized tools and project/task management | **EXTENSION REQUIRED** | Broker and task event IDs are foundations. Resolved effects, project access policy and task lifecycle remain distinct requirements. |
| Provenance, verified acquisition and procedural learning | **EXTENSION REQUIRED** | Memory has a source field. Evidence, knowledge revisions, competing claims and procedure validation need durable semantics. |
| Research agendas, unattended research and isolated experimentation | **EXTENSION REQUIRED** | Local baselines and stores help. Agenda tracking, isolation, approvals, stop conditions and evaluation need implementation. |
| Hardware management, resource-aware scheduling and background or OS startup | **EXTENSION REQUIRED** | Synchronous runtime and permanent CLI exist. Hardware ceilings, scheduling and service lifecycle are future work. |
| Backup and recovery, migration, rollback and stable-release updates | **EXTENSION REQUIRED** | Data paths and schema gates exist. Consistent backup/restore and update verification workflows do not. |
| Proprietary specialized models and alternative text inference | **READY** | Existing Provider contract can front other text engines. Training and nontext integration are outside this review. |
| Deterministic mathematical engines | **EXTENSION REQUIRED** | A shared backend can integrate computation. Execution permissions and evidence should be distinct from text inference. |
| Distributed execution | **UNKNOWN** | Trust, coordination, ownership and recovery semantics remain undecided. |
| Comprehensive acceptance | **EXTENSION REQUIRED** | M0–M2 controlled cases exist. Platform, recovery and live-model coverage remains to be established. |

The review found no architectural conflict that requires a rewrite. Approval and sequencing decisions are in [Optimization plan](OPTIMIZATION_PLAN.md).
