# M4 performance

Measurements used Linux x86-64, Python 3.12.14, SQLite 3.53.1 and three reported CPUs. Run `python -m tools.m4_bench` for operations and `python -m tools.m3_runtime_bench` for ordinary conversations. For the comparison, run the existing conversation harness unchanged from an isolated checkout of `ba474ab` against the same Python and host. All data and provider responses are synthetic. Each cell is median / nearest-rank p95 in milliseconds.

| Conversation path | Baseline | Final M4 |
| --- | --- | --- |
| Help, fresh process | 128.417 / 139.448 | 108.315 / 137.557 |
| Status, fresh database | 154.759 / 161.099 | 144.041 / 155.398 |
| Ordinary turn | 4.891 / 9.150 | 6.044 / 10.543 |
| Grounded turn | 5.101 / 7.127 | 6.590 / 10.502 |

The conversation harness measures seven cold subprocess samples and 200 warm turns per scenario after five warmups. Each measured turn made one adapter call. Two additional M4 checks observed medians of 5.944 and 7.821 ms for ordinary turns, 9.653 and 6.365 ms for grounded turns and 188.289 and 127.563 ms for startup help. The spread on the shared host prevents attributing these differences to a production regression or improvement. Ordinary operations still initialize their existing stores lazily with respect to M4 tables.

The operational benchmark uses 20 samples after two warmups per dataset. Seed jobs span two projects and mixed states. Calculation and scratch rows include the claim and verified-completion transactions. Approval excludes human response time. Planning uses the real gateway and a counted fake provider. Evidence runs over a disposable scoped Knowledge Web fixture.

| Operation | 100 seed jobs | 1,000 seed jobs | 10,000 seed jobs |
| --- | --- | --- | --- |
| discovery | 0.131 / 0.286 | 0.127 / 0.322 | 0.171 / 0.304 |
| arguments | 0.025 / 0.095 | 0.025 / 0.036 | 0.027 / 0.152 |
| policy | 0.006 / 0.018 | 0.006 / 0.009 | 0.006 / 0.011 |
| propose | 3.174 / 5.870 | 3.336 / 14.625 | 4.218 / 11.340 |
| submit | 2.896 / 6.329 | 3.148 / 12.869 | 3.267 / 6.307 |
| calculate | 7.081 / 9.529 | 6.510 / 21.261 | 7.334 / 23.309 |
| status | 0.365 / 1.015 | 0.338 / 0.805 | 0.382 / 0.641 |
| audit | 0.599 / 0.938 | 0.383 / 5.199 | 0.409 / 0.781 |
| recovery list | 0.904 / 2.667 | 1.066 / 8.676 | 0.981 / 1.992 |
| diagnostics | 0.616 / 1.821 | 0.575 / 2.394 | 1.242 / 2.182 |
| evidence | 0.545 / 1.397 | 0.604 / 5.063 | 0.645 / 1.106 |
| plan | 7.950 / 13.079 | 8.207 / 26.733 | 9.876 / 22.393 |
| approval | 3.564 / 5.942 | 3.640 / 13.896 | 4.966 / 10.127 |
| scratch | 7.451 / 10.789 | 6.529 / 30.293 | 8.166 / 15.607 |

A status lookup used one SELECT, scoped audit used two and diagnostics used two at all three dataset sizes. The query planner used the job primary-key index for status and the partial `op_recovery` index for paginated recovery. Before the partial index, the 10,000-job median recovery-page time was 2.482 ms. The final run measured 0.981 ms. The real fixture executed 20 measured planning calls for 20 plans per dataset.

The closed conversations database used 233,472, 614,400, 4,349,952 bytes respectively. At 10,000 seed jobs, current RSS was 24,052 KiB and peak RSS was 25,656 KiB in the synthetic benchmark process. The database sizes include the fixture's additional operations and indexes. The timings exclude real inference latency. Current and peak process memory are Linux observations and do not establish target workstation resource use.
