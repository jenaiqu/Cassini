# M5 performance

Run `python -m tools.m5_bench` in the repository and `python -m tools.m3_runtime_bench` in both the baseline and current checkout using the same interpreter. These measurements use Linux x86-64, Python 3.12.14, SQLite 3.53.1 and three reported CPUs. Mission numbers come from 20 measured disposable missions after two warmups with synthetic terminal consent. Numbers are median / nearest-rank p95 milliseconds.

| Operation | ms |
| --- | --- |
| Create mission | 3.305 / 5.074 |
| Persist approval, excluding user input | 3.824 / 8.117 |
| Inspect grant | 0.446 / 0.840 |
| Generate objective and child | 2.978 / 3.895 |
| Inspect graph | 0.608 / 0.991 |
| Persist plan revision | 2.642 / 3.233 |
| Advance through verified M4 execution | 11.073 / 13.184 |
| Save checkpoint | 2.982 / 3.777 |
| Inspect recovery snapshot | 0.498 / 0.813 |

Graph inspection used three SELECTs and the mission workload made zero provider calls. Process RSS grew from 23,576 to 23,824 KiB. This is a small graph fixture. It does not characterize near-limit graph performance.

The matched ordinary runtime comparison against `0a962c8` measured medians of 85.493 → 85.681 ms for fresh help, 4.622 → 5.996 ms for ordinary synthetic turns, and 5.359 → 8.162 ms for grounded turns. There were 200 calls for 200 turns on each route. Ordinary conversation does not open mission tables. The single pair does not isolate storage or host variability, so it does not establish a causal regression or improvement.
