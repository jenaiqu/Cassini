# Quasar post-M2 performance baseline

Measured against `c05f345` in the review workspace. These are runtime-only measurements with deterministic providers, synthetic notes and disposable SQLite files. Actual inference, GPU performance and energy were outside scope.

## Environment and method

- Linux x86-64 kernel 6.18.64, glibc 2.41, Python 3.12.14, SQLite 3.53.1 with FTS5. Intel Xeon Platinum 8573C host. Affinity exposed 3 CPUs with a cgroup quota of 2 CPU equivalents and 8 GiB memory. Files were on the workspace volume. No host filesystem-cache flush or exclusive load control.
- Timed using `perf_counter_ns` except the runtime's own memory and context timers. Tables use milliseconds and report median / nearest-rank p95. Startup ran two warmups and seven samples per case. SQLite read timings used two warmups and eleven samples. At these sample counts p95 for startup and reads is effectively the maximum. Inserts are a single full population per size. File sizes are after close unless stated otherwise.
- Cold CLI means a fresh subprocess. Fresh status additionally means a new data path. Python caches and OS filesystem caches could remain warm. Tests and benchmarks did not use the default data directory or configuration.
- Historical results in HANDOFF are context, including 130.41 ms median cold status, 5.71 ms warm interaction, 0.082 ms context and 0.175 ms memory. Workloads differ in history, note count, pin density and query mix. The differences here are measurements on this workload and do not establish a regression.

## Startup

| Case | Median / p95 ms |
| --- | ---: |
| CLI help, fresh subprocess | 103.20 / 112.18 |
| CLI status, fresh subprocess and data path | 125.06 / 143.62 |
| CLI status, fresh subprocess and existing empty DBs | 110.77 / 113.11 |
| Runtime initialization, new DBs in current process | 20.60 / 22.17 |
| Runtime opening existing DBs in current process | 4.19 / 4.78 |
| Runtime close of existing DBs in current process | 1.42 / 1.61 |

A separate `-X importtime` help invocation reported cumulative CLI imports at 78.54 ms, Quasar runtime at 41.59 ms and provider adapter at 23.82 ms. These are nested timings and cannot be added. CLI help never constructs Quasar. The help path still imports the runtime and HTTP adapter. Fresh status adds DB initialization. Seven actual administrative entry-point invocations with a fake adapter and synthetic config made zero model calls (models list, status, diagnostics, version, conversations list, memory list, and memory search).

## Memory scalability

Each dataset mixed eight topics, seven maintenance actions, several details, four note kinds, tags, and global/Atlas/Boreal scopes. Text had a unique record number. Roughly one note in eight was pinned. Two fixtures with rare terms existed at each size, one global and pinned and one scoped to Boreal. The unscoped rare query retrieved both. The Atlas rare query retrieved only the global one. Scoped common hits were all global or Atlas and the unscoped common lookup reached the eight-result limit. The 1,000-character reference block included its eligible pin and excluded the competing private note. A pin still appeared when the query had no match. The long query used two rare terms followed by 10,000 distinct synthetic terms and retained the expected scoped rare result within the 32-word search limit.

| Memories | Pins | Insert total ms | Main DB bytes | Rare recall | Common recall | Scoped common | Long scoped |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 14 | 96.18 | 90,112 | 0.057 / 0.155 | 0.154 / 0.275 | 0.147 / 0.170 | 0.432 / 0.464 |
| 1,000 | 126 | 553.89 | 520,192 | 0.083 / 0.179 | 0.888 / 1.024 | 0.721 / 0.754 | 0.728 / 0.791 |
| 10,000 | 1,251 | 5,036.25 | 4,812,800 | 0.075 / 0.127 | 8.824 / 10.730 | 6.905 / 8.296 | 0.683 / 0.825 |

| Memories | Reference block, rare | Reference block, common | Reference block, scoped common |
| ---: | ---: | ---: | ---: |
| 100 | 0.139 / 0.249 | 0.318 / 0.450 | 0.292 / 0.517 |
| 1,000 | 0.616 / 0.722 | 1.575 / 1.732 | 1.480 / 1.894 |
| 10,000 | 5.957 / 6.416 | 15.771 / 51.096 | 12.005 / 13.724 |

Insertion uses a transaction per memory and includes synchronous FTS update. Rare hits stayed flat. The deliberately frequent common terms match most rows and expose ranking cost. Pins are materialized before results are packed. The 51.096 ms result is the slowest of eleven samples, so its persistence is unknown. The review stopped at 10k because it exposed both scaling costs within the review budget. The 100k case may behave differently and was not measured.

## Conversation scalability

Separate DBs contained one conversation with fixed-pattern request/reply pairs and changing ordinal. Default history was capped at 20 turns. Assembly used a 4,096-token estimate limit and no reference notes. After measuring, each store was closed and reopened. The same conversation and last turn were recovered and one more turn was persisted successfully.

| Completed turns before reopen | Write request + reply | Recent history | Assemble loaded history | Combined read + assemble | History turns included | DB bytes after one additional turn |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | 3.865 / 4.549 | 0.081 / 0.127 | 0.032 / 0.052 | 0.114 / 0.362 | 10 | 12,288 |
| 100 | 3.659 / 5.006 | 0.138 / 0.208 | 0.068 / 0.155 | 0.220 / 0.923 | 20 | 61,440 |
| 1,000 | 3.597 / 5.130 | 0.140 / 0.179 | 0.066 / 0.068 | 0.211 / 0.320 | 20 | 454,656 |

Recent history and assembly showed no material median increase from 100 to 1,000 turns once the window filled. This does not cover unusually long turn text. In a separate metadata workload with 1,000 conversations containing one turn each, warm status took 10.871 / 15.746 ms and issued 1,001 SELECTs on the conversation connection, plus a memory count on the brain connection.

## Sustained operation and operation counts

One scoped conversation, 1,000 stored memories, a frequent maintenance query and a fixed stub response. Five warmup turns were excluded. All 200 measured turns completed, with **200 provider calls**, zero runtime errors and zero reported persistence or ledger errors. One extra turn was traced after the timed run.

| Metric | Result |
| --- | ---: |
| Integrated warm submit | 6.674 / 11.652 ms |
| Memory retrieval and block rendering | 1.584 / 3.144 ms |
| Context assembly | 0.084 / 0.222 ms |
| Sampled current RSS before → after | 22,132 → 22,140 KiB |
| Process RSS high-water before → after | 22,424 → 22,424 KiB |
| Process file descriptors immediately before close → after close | 11 → 4 |
| Conversation main file before → after (includes warmup and traced turn) | 12 → 128 KiB |
| Ledger main file before → after (includes warmup and traced turn) | 8 → 32 KiB |
| Brain main file before → after | 508 → 508 KiB |

RSS and high-water are from `/proc/self/status` and include earlier benchmark groups in the same process. There was no observed growth in the high-water reading or open DB handles after this close. A 200-turn run does not establish long-term leak freedom. File sizes are page-granular and exclude transient write journals.

| DB | Normal resumed successful turn, observed top-level SQL |
| --- | --- |
| Conversation | 4 SELECTs (3 header reads and 1 bounded tail), 2 INSERTs, 2 BEGIN and 2 COMMIT |
| Brain | 2 SELECTs (pinned and FTS), no writes. FTS generated 771 additional SQLite trace callback lines beginning with SQL comments on this query. They are not separate application SQL calls. |
| Usage | 1 INSERT, 1 BEGIN and 1 COMMIT |

That is six top-level reads, three writes/commits, and one provider invocation. A new conversation additionally commits a header but can skip tail replay. A fallback may result in more than one provider call and usage record. Admin commands do not route through Gateway.

### Representative SQLite query plans

| Query | Observed plan |
| --- | --- |
| Event tail by conversation, descending sequence and bounded length | Index search by `task_id` using the unique `(task_id, seq)` index |
| Grouped conversation enumeration ordered by oldest event ID | Covering-index scan with a temporary B-tree for order |
| Pins in updated/ID order, no project filter | Memory-table scan with temporary B-tree for order |
| FTS match ranked by BM25 and tied by update/ID | FTS virtual-table index, primary-key lookup of memory row, temporary B-tree for order |
| Usage cost sum for one provider | Usage-table scan |

## Failure and recovery evidence

| Path | Verified in the passing suite |
| --- | --- |
| Interrupted HTTP response and target errors | T18 covers interrupted transport, fallback on 413 and 403 cooldown behavior. T13 checks target-level fallback and request-level abort. |
| Rate-limit response | T12 checks 429 and Retry-After parsing. T13 checks cooldown, remainder and quota behavior. T14/T26 exercise loopback rate-limit fallback. |
| Missing credentials | T02/T14 reject missing or blank required keys while supporting explicit loopback keyless config. T25 confirms no-config CLI failure retains the request and reports no free provider. Runtime routing skips unavailable credentials before adapter construction. |
| Capacity and paid-only roles | T22 preserves mandatory text. T26 verifies zero provider requests for over-capacity and paid-only submissions and durable input. |
| Write failures and recovery | T24 returns the generated reply with a persistence warning. T26 covers request write failure with zero new calls, interruption, reopening and explicit retry. It also checks visible ledger failure without losing the reply. T21 checks reopened history. |

The separate offline diagnostic confirmed credential matches in optional memory and history, ambient HTTP proxy registration on the opener without sending, permissive Unix creation modes and declared-paid smoke dispatch through mocks. See [Optimization plan](OPTIMIZATION_PLAN.md).

## Reproduce in this workspace

From the checkout root, with the existing virtual environment:

```sh
PYTHONPATH=. .venv/bin/python .venv/quasar-review/bench.py
PYTHONPATH=. .venv/bin/python .venv/quasar-review/checks.py
```

The scripts, raw `results.json` and `checks.txt` are local ignored review materials under `.venv/quasar-review/`. The scripts create fresh subdirectories there and remove test DBs on exit. Those files are retained for this workspace and will not accompany a clean checkout. The workloads, case counts, plans and correctness expectations above specify how to reproduce equivalent measurements elsewhere. The timing script uses Linux process/cgroup files only for environment and resource measurements. Always pass an explicit disposable data path and a nonexistent or synthetic configuration to startup checks.

Regression and checks completed in the same checkout:

```sh
.venv/bin/python -m pytest -q -p no:cacheprovider
.venv/bin/ruff check --no-cache .
.venv/bin/python tools/check_size.py cassini
.venv/bin/python tools/check_size.py tools
.venv/bin/python -m compileall -q cassini tools tests
.venv/bin/python -m cassini --help
.venv/bin/python -m cassini version
```

```text
601 passed in 12.52s
All checks passed!
Quasar 0.0.1
```

Both size commands and compilation exited zero. Compiler output was redirected to a temporary cache via `PYTHONPYCACHEPREFIX` and removed afterwards. CLI help returned zero. Frozen hashes and working-tree state were checked against the existing commit. No real credentials, production database, external service or live inference were used.
