# M6 completion performance

Run `python -m tools.m6_bench` on clean checkouts of `ad5274f` and `8cd7a02` with the same interpreter. The measured worker code was unchanged by the subsequent native startup hardening. These runs used Linux x86-64, Python 3.12.14, SQLite 3.53.1 and three reported CPUs. The fixture uses disposable databases, 11 measurements after two warmups and synthetic terminal consent. Values are median / nearest-rank p95 in milliseconds.

| Path | Baseline | Completion |
| --- | --- | --- |
| Status | 0.325 / 0.597 | 0.300 / 0.379 |
| Empty worker tick | 0.441 / 0.914 | 0.598 / 0.707 |
| Verified deterministic worker tick | 13.287 / 17.864 | 10.915 / 12.478 |

Both workloads made zero provider calls. Current RSS was 23,900 → 24,244 KiB on the baseline and 23,700 → 24,064 KiB on the completion checkout. This pair is too small to attribute the timing difference to a specific change. It shows the cost of the measured paths only. A separate process fixture establishes that an interactive reservation blocks background admission and is released on process death.

Remaining measurements include interactive latency under sustained contention, CPU and VRAM on the target workstation, reservation wait distributions, large queue scans, maintenance throughput, deadline behavior, and checkpoint and recovery latency. No hardware fit or live-model quality was inferred from the fixture.

## Final integration campaign

Paired `python -m tools.m6_bench` runs used the same Linux x86-64 host, Python 3.12.14, SQLite 3.53.1 and three reported CPUs. Each row shows median / nearest-rank p95 milliseconds from 11 measurements after two warmups.

| Path | 0c7d037 | Final integration |
| --- | --- | --- |
| Status | 0.301 / 0.456 | 0.285 / 0.372 |
| Empty tick | 21.166 / 24.418 | 21.001 / 32.999 |
| Admission, execution and settlement of a verified arithmetic tick | 36.104 / 47.657 | 39.198 / 45.828 |

The existing 20 ms CPU counter sampling interval accounts for most of the empty-tick median. The change in the empty-tick tail is unresolved. Each p95 is the largest of 11 samples, and the only new step on this empty path is a monotonic freshness check. Current RSS moved from 24,052 to 24,408 KiB on the baseline and from 23,776 to 24,140 KiB on final integration.

`python -m tools.m6_campaign_bench` measures a new disposable research-and-maintenance workload. One-target maintenance took 25.145 / 26.250 ms. A tick and report after reopening took 24.207 / 25.729 ms, excluding runtime and lease startup. The distribution of per-run checkpoint medians was 2.390 / 3.750 ms. The complete 13-run harness used 0.946 process CPU seconds and ended at 24,312 KiB RSS. Both fixtures made zero provider calls.

These measurements cover bounded local work. Idle-process CPU, sustained interactive latency, query-count distributions, large queues, Windows performance and live-model latency remain unmeasured.

## Local Model Manager and CLI startup

Paired `python -m cassini version` and `status` runs used the same Linux environment with a disposable data directory, an absent TOML file, 11 interleaved measurements and two warmups. Times are median / nearest-rank p95 in milliseconds.

| Path | 384f15c | Final campaign |
| --- | --- | --- |
| Version | 77.85 / 105.00 | 78.77 / 111.68 |
| Status | 107.44 / 120.72 | 110.51 / 135.67 |

An earlier paired run found a 114.37 ms version median against an 81.75 ms baseline because parsing eagerly loaded inference and model-management code. Moving those imports into the commands that use them restored a comparable startup median. The final sample is small and the observed tail timings vary. The fixture emitted zero inference requests. Real Windows timing, model throughput and idle memory pressure remain unmeasured.
