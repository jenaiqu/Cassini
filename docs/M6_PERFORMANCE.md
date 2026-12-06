# M6 completion performance

Run `python -m tools.m6_bench` on clean checkouts of `ad5274f` and `8cd7a02` with the same interpreter. The measured worker code was unchanged by the subsequent native startup hardening. These runs used Linux x86-64, Python 3.12.14, SQLite 3.53.1 and three reported CPUs. The fixture uses disposable databases, 11 measurements after two warmups and synthetic terminal consent. Values are median / nearest-rank p95 in milliseconds.

| Path | Baseline | Completion |
| --- | --- | --- |
| Status | 0.325 / 0.597 | 0.300 / 0.379 |
| Empty worker tick | 0.441 / 0.914 | 0.598 / 0.707 |
| Verified deterministic worker tick | 13.287 / 17.864 | 10.915 / 12.478 |

Both workloads made zero provider calls. Current RSS was 23,900 → 24,244 KiB on the baseline and 23,700 → 24,064 KiB on the completion checkout. This pair is too small to attribute the timing difference to a specific change. It shows the cost of the measured paths only. A separate process fixture establishes that an interactive reservation blocks background admission and is released on process death.

Remaining measurements include interactive latency under sustained contention, CPU and VRAM on the target workstation, reservation wait distributions, large queue scans, maintenance throughput, deadline behavior, and checkpoint and recovery latency. No hardware fit or live-model quality was inferred from the fixture.
