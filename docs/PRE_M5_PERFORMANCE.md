# Pre-M5 performance and reproduction

Cloud Linux x86-64 reported three CPUs, Python 3.12.14 and SQLite 3.53.1. The starting commit was `c4219f0`. Run the commands below with the same interpreter, disposable data directories, and no live provider. Run the first three on an isolated checkout of the starting commit and on the final checkout. The fourth compares the old and new queries on the same seeded database and asserts complete result equality before timing.

```sh
python -m tools.m3_runtime_bench
python -m tools.m4_bench
python -m tools.m3_bench --sizes 100 1000 10000 100000
python -m tools.pre_m5_bench --entities 100000
```

All cells are median / nearest-rank p95 in milliseconds unless specified. Runtime uses seven cold CLI observations and 200 sustained synthetic turns per workload after five warmups. Each ordinary and grounded scenario used exactly one model call per turn. The graph fixtures use two warmups and 11 samples, so their p95 is the sample maximum. The operations fixture uses two warmups and 20 samples.

## Conversation and startup

| Path | Baseline first | Final first | Baseline repeat | Final repeat |
| --- | --- | --- | --- | --- |
| Help | 120.407 / 174.674 | 106.335 / 118.710 | 162.504 / 251.174 | 109.604 / 138.848 |
| Fresh DB status | 157.429 / 212.640 | 183.986 / 206.666 | 122.578 / 134.485 | 273.236 / 303.022 |
| Ordinary turn | 4.982 / 7.416 | 6.439 / 14.075 | 5.515 / 8.317 | 6.372 / 12.365 |
| Grounded turn | 6.257 / 11.512 | 8.676 / 21.698 | 8.383 / 19.218 | 7.521 / 25.085 |

An alternating cold-help run, with two warmups and ten samples per checkout, measured **167.393 / 239.619 → 108.729 / 149.086 ms**. Help can now exit before importing Quasar. Fresh status still initializes the runtime and databases, and grew slower in these samples. Ordinary turns also measured slower in both runs. Grounded medians changed direction across runs. Shared storage timing was variable, and the later isolated profile attributed 1.375 cumulative seconds to 437 conversation appends in a 205-turn fixture plus separate persistence probes. SQLite connection commit calls accounted for 1.577 seconds across the profiled workload including fixture setup. Ordinary chat does not open operations tables. These results do not establish an ordinary-turn speedup. Durability pragmas and transaction boundaries were retained.

## Knowledge Web

| Rows | Common FTS baseline | Common FTS final | Selective FTS baseline | Selective FTS final | Context baseline | Context final |
| --- | --- | --- | --- | --- | --- | --- |
| 100 | 2.076 / 2.886 | 1.085 / 1.216 | 1.047 / 1.526 | 0.503 / 0.784 | 1.600 / 1.903 | 0.691 / 0.984 |
| 1,000 | 3.325 / 23.367 | 1.938 / 2.362 | 0.925 / 1.224 | 0.536 / 0.803 | 1.096 / 2.957 | 0.853 / 1.116 |
| 10,000 | 13.605 / 15.063 | 14.441 / 16.044 | 0.647 / 1.425 | 0.577 / 1.122 | 0.846 / 1.381 | 1.015 / 3.005 |
| 100,000 | 205.752 / 243.808 | 170.095 / 174.794 | 0.495 / 0.532 | 0.576 / 0.674 | 0.796 / 1.084 | 0.717 / 0.790 |

A rare match still uses one SQL statement, and reference assembly uses two. Broad FTS still ranks all qualifying matches, but SQLite sorts a bounded list of IDs and scores before evaluating full result fields. Scope, lifecycle, kind and privacy are applied before the limit. Queries with a status filter require status-aware ranking and keep the original path. Narrowing candidates before access/eligibility filtering was rejected because it risks missing legitimate results.

## Operations

| Seed jobs | Status baseline | Status final | Scratch baseline | Scratch final | Plan baseline | Plan final | Recovery page baseline | Recovery page final |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 100 | 0.336 / 0.415 | 0.538 / 1.089 | 5.119 / 6.390 | 7.871 / 12.681 | 5.255 / 6.091 | 10.222 / 17.526 | 0.599 / 0.702 | 1.244 / 2.042 |
| 1,000 | 0.344 / 0.498 | 0.667 / 0.998 | 6.869 / 8.664 | 9.394 / 18.757 | 6.745 / 7.718 | 8.585 / 11.914 | 0.905 / 1.243 | 1.839 / 2.616 |
| 10,000 | 0.367 / 0.514 | 0.547 / 1.344 | 6.810 / 8.563 | 8.525 / 22.294 | 7.515 / 9.817 | 8.987 / 16.762 | 0.967 / 1.174 | 1.860 / 2.578 |

Final 10,000-job status used one SELECT, audit used two and diagnostics used two. Each dataset measured 20 successful plans with 20 synthetic calls. The 10,000-job conversations file occupied 4,349,952 bytes. Current RSS was 24,068 KiB and peak RSS was 25,540 KiB after that run. The hardened path checks additional storage metadata. The contention regression is deterministic: a schema-3 reader can reopen and inspect while a separate connection reserves its write. Baseline demanded that write reservation even for inspection. This pass keeps query-count and integrity checks as gates. Timing remains a soft platform-dependent measure.

## Same-database comparison

The two series ran in old/new/new/old order over the same persisted data. This separates the query change from reseeding, ID ordering and some host timing drift. The result sets, order and projected fields were checked for equality.

| Query at 100,000 entities | Baseline series 1 / 2 (medians) | Final series 1 / 2 (medians) |
| --- | --- | --- |
| Common, one term | 174.369 / 172.852 | 172.405 / 173.182 |
| Selective, one term | 0.492 / 0.459 | 0.569 / 0.518 |
| Broad, two terms | 210.928 / 178.246 | 188.796 / 174.550 |

The single-term gain from reseeded fixtures did not reproduce at scale on the same dataset. The broad two-term result was faster in both series, and selective lookup added roughly 0.06–0.08 ms. The retained projection reduces wide-row sorting work without changing answer semantics. Broad FTS is still the principal retrieval bottleneck.

On 1,000 conversations with a completed turn each, the full listing fell from **12.379 / 16.334 to 5.033 / 6.190 ms**, with identical ordering and records. The implementation makes one SELECT for listing. The baseline used one query for IDs plus one for each conversation header.
