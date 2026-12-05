# Quasar post-M2 corrective acceptance

The corrective pass started on local `main` at `c05f345`. T01–T26 were already complete. The checked-out review reports were preserved. T27–T33 are independent local checkpoints. The permanent CLI, provider-neutral runtime, existing three databases, append-only request logging and free-only product policy remain in place.

## Findings and corrections

| Finding | Root cause and correction | Changed production files | Regression evidence and checkpoint | Remaining limits |
| --- | --- | --- | --- | --- |
| QAR-01 · Credential in outbound context | Exact-value checks covered current input but missed stored content. The runtime now uses known configured values to omit contaminated memory blocks and complete dialogue pairs, then checks every assembled message before dispatch. Existing input, authentication and reply protection still apply. | `cassini/runtime.py`, `cassini/runtime_context.py`, `cassini/cli.py` | T27 exercises both older stored-content paths with fake providers, clean content, blocked mandatory context and authentication value delivery to its own adapter. `b007677` | Protects exact known values in outbound messages. Historical records remain stored. A credential previously present in real data should be rotated and relevant records handled using the README recovery instructions. |
| QAR-03 · Paid smoke dispatch | The diagnostic built adapters directly without checking billing status. It now skips paid providers before resolving a key, constructing an adapter or probing. | `tools/smoke.py` | T28 checks paid-only and mixed selections, zero paid calls and key lookups, and free-target deduplication. `e65d454` | Declared billing status is supplied by the owner. Strict paid authorization is future work. |
| QAR-02 · Ambient proxy on loopback | urllib's default opener added proxy handlers regardless of destination. Both transport shapes choose direct routing for an explicitly loopback host. | `cassini/config.py`, `cassini/openai_provider.py` | T29 reproduces the failure using real local HTTP endpoints and a local test proxy. Afterward only the direct endpoint received the request and auth header. IPv6 loopback and remote proxy selection were checked without a connection. `edffa2d` | Hostname resolution remains an OS responsibility. No live remote service was contacted. |
| QAR-04 · Permissive new storage | Directory creation and SQLite relied on general creation defaults. Quasar requests private creation for every new runtime data-directory component and creates new main DB files exclusively with mode `0600`. | `cassini/runtime.py` | T30 verifies mode `0700` on new directories and `0600` on all main DBs, WAL/SHM and rollback journal files under Linux umasks 000 and 022. Existing file modes and reopen behavior are covered. `ee2bc65` | Existing access settings are preserved, and shared locations need owner review. Windows ACL inheritance depends on OS/Python support and location. No Windows permission test was run. |
| QAR-05 · Unbounded HTTP reads | Both transport shapes buffered the entire body. Built-in reads now request at most 8 MiB plus one byte, closing responses on exit. Oversize bodies get a fixed terminal provider error. The adapter also checks injected payloads before parsing. | `cassini/openai_provider.py` | T31 covers successful and error bodies, the exact limit, sanitized failures, closure, a single recorded failed attempt and zero alternate calls after oversize. T18 still verifies truncated replies receive the existing retryable transport classification. `582e53c` | The 8 MiB cap is an application ceiling for a single JSON completion and its metadata. It is independent of the existing socket timeout. A provider may have executed before the client rejects its response. An injected transport owns the allocation before returning its payload. |
| QAR-06 · Status N+1 queries | Status built a conversation list to count it. It now groups first events in one SQL statement and streams them through the existing header validation. | `cassini/eventlog.py`, `cassini/conversations.py`, `cassini/runtime.py` | T32 covers empty and reopened stores, header-only/completed/failed/incomplete cases, preservation of invalid-header exceptions and constant query count. `2e7fc57` | Grouping still scans the event index. Status still validates one header per conversation. The explicit list API keeps its existing behavior. |
| QAR-07 · Pin rendering materialized all matches | The pin path loaded full memory objects and repeatedly counted rendered characters. It now streams only the required columns, tracks characters once and stops if no line can fit. | `cassini/brain.py` | T33 covers a later short pin after an oversized one, scoped ranks, deduplication and avoiding object construction for rejected pins. An offline comparison matched 240 context blocks byte for byte and matched 20 recall result sets. `924ff78` | SQLite can still scan and sort for pin order, and broad FTS queries still rank their matches. The schema and ranking are unchanged. |

## Controlled before and after

Both runs used the original [benchmark methodology](PERFORMANCE_BASELINE.md) on the same Linux x86-64 workspace with Python 3.12.14 and SQLite 3.53.1. Before means after the safety changes at `582e53c`, before T32 and T33. After means `924ff78`. Wall-clock values are median / p95 in ms. The read samples were small and the filesystem cache was not reset. Runtime inference was a deterministic stub.

| Workload | Before | After |
| --- | ---: | ---: |
| Status conversation SQL SELECTs, 1,000 conversations | 1,001 | 1 |
| Status wall time, 1,000 conversations | 11.08 / 11.79 | 4.07 / 4.34 |
| Rare-term reference block, 10,000 memories | 6.29 / 7.03 | 3.36 / 3.77 |
| Common-term reference block, 10,000 memories | 16.09 / 17.08 | 13.39 / 14.28 |
| Project-scoped common reference block, 10,000 memories | 12.88 / 13.95 | 11.12 / 11.85 |
| Warm turn memory retrieval and rendering, 1,000 memories | 1.54 / 1.99 | 1.23 / 1.88 |
| Warm turn context assembly | 0.094 / 0.160 | 0.096 / 0.201 |
| Warm turn total, 200 measured turns | 6.57 / 8.06 | 6.63 / 9.32 |
| Stub calls per measured turn | 200 / 200 | 200 / 200 |
| Current RSS before → after the measured turns, KiB | 22,168 → 22,176 | 21,996 → 22,016 |
| RSS high-water before → after the measured turns, KiB | 22,296 → 22,296 | 22,036 → 22,036 |

Scoped common rendering was faster in the 1,000- and 10,000-note cases. The 100-note measurements were mixed and the end-to-end warm turn showed no speed gain. The read-cost improvements apply to the measured status and rendering paths. RSS includes prior benchmark groups in the same process. Both runs returned to four file descriptors on close. These short runs do not establish long-term leak behavior.

The isolated runner and raw records `before.json`, `after.json` and `equivalence.txt` are retained under `.venv/quasar-review/corrective/` in this workspace. The tracked review explains the workload and test expectations for reproducing the measurements without that local directory.

## Scope and release limits

The original tests and task specifications were preserved, and all three contract modules remained byte-identical to the starting checkpoint. Acceptance used controlled local HTTP and fake providers. Windows ACL behavior and real model behavior were outside the tested environment. No external inference was performed.

Deferred review items include QAR-08's duplicate resume-header reads, eager admin/CLI startup, a new SQLite pin index, and changes to ranking or accounting queries. Resume lookups and warm assembly remain small, and the observed pin and status gains did not require database migrations, new cache layers or architectural changes. M3 and paid inference authorization remain separate work.
