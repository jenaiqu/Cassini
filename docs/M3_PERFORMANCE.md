# M3 performance measurements

## Reproduction

Measurements used Linux 6.18.64 x86-64, glibc 2.41, Python 3.12.14, SQLite 3.53.1 with FTS5 and three reported CPUs. The final implementation was `ce88dba` on local main. These are elapsed times from disposable SQLite databases on this host. Interactions used the in-process synthetic provider. Disk and scheduler variation affect tail latencies.

```sh
python -m tools.m3_runtime_bench
python -m tools.m3_bench --sizes 100 1000 10000 100000
python -m tools.m3_eval
```

Each command prints JSON. To reproduce the M2 comparison with the same interpreter and harness, run the following Python from the final checkout. It checks out only the baseline package in a temporary directory.

```python
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

script = Path("tools/m3_runtime_bench.py").resolve()
with tempfile.TemporaryDirectory() as directory:
    archive = subprocess.check_output(["git", "archive", "--format=zip", "5d09aed", "cassini"])
    with zipfile.ZipFile(io.BytesIO(archive)) as files:
        files.extractall(directory)
    env = {**os.environ, "PYTHONPATH": directory}
    subprocess.run([sys.executable, str(script), "--ordinary-only"], cwd=directory, env=env, check=True)
```

## Graph reads and persistence

Each cell reports median / nearest-rank p95 in milliseconds after two warmups and 11 measured samples. At this sample count p95 is the largest observation. The graph contains two projects, differing equipment and maintenance text, a sparse chain, a hub, a semantic cycle, conflicting claims, a source, experimental evidence and a procedure. Roughly a fifth of the generated concepts are private. A selective query hits three records, whereas “maintenance” matches most of the corpus. The fixture verifies retrieval scope, graph bounds, evidence, conflict labels, valid export and recovery before accepting a run. Random IDs influence ties.

| Operation (ms) | 100 entities | 1,000 entities | 10,000 entities | 100,000 entities |
| --- | --- | --- | --- | --- |
| Entity by ID | 0.094 / 0.168 | 0.091 / 0.215 | 0.095 / 0.189 | 0.117 / 0.568 |
| Rare FTS, three hits | 0.474 / 0.571 | 0.496 / 0.624 | 0.457 / 0.590 | 0.545 / 1.047 |
| Common FTS, top ten | 1.072 / 1.313 | 1.826 / 2.316 | 11.835 / 24.140 | 190.453 / 196.375 |
| Typed lookup in second project | 0.908 / 1.008 | 0.861 / 0.986 | 0.924 / 1.371 | 1.097 / 1.447 |
| Typed neighbors, up to 20 | 0.470 / 0.655 | 0.675 / 0.837 | 0.698 / 0.833 | 0.730 / 1.223 |
| Walk, three hops / 20 edges | 2.051 / 2.300 | 0.765 / 0.900 | 0.751 / 0.958 | 0.810 / 1.333 |
| Current supporting edges | 0.279 / 0.353 | 0.296 / 0.338 | 0.340 / 0.476 | 0.322 / 0.421 |
| Claim revision inspection | 0.165 / 0.265 | 0.155 / 0.325 | 0.150 / 0.220 | 0.202 / 0.281 |
| Reference context, 1,000 characters | 0.772 / 0.875 | 0.763 / 0.949 | 0.656 / 0.789 | 0.935 / 1.116 |
| Duplicate entity submission | 0.207 / 0.336 | 0.206 / 0.342 | 0.204 / 0.251 | 0.252 / 0.441 |
| Three-item export with validation | 0.694 / 0.859 | 0.725 / 1.044 | 0.641 / 0.732 | 0.747 / 1.102 |

| Entities | Atlas edges¹ | Seed (s) | Migration (ms) | Closed DB (bytes) | Reopen + check (ms) | RSS / peak (KiB) |
| --- | --- | --- | --- | --- | --- | --- |
| 100 | 38 | 0.05 | 1.89 | 278,528 | 4.03 | 20,004 / 20,004 |
| 1,000 | 326 | 0.34 | 2.42 | 1,228,800 | 6.44 | 21,340 / 21,340 |
| 10,000 | 3,219 | 3.90 | 1.84 | 10,145,792 | 19.04 | 22,652 / 22,800 |
| 100,000 | 32,148 | 50.24 | 1.80 | 95,506,432 | 371.35 | 23,480 / 25,172 |

¹ Relationship counts are for the fixture’s Atlas project before proposal loading and revision churn. Entity counts in the first column cover both projects. Database bytes include both projects, proposals, FTS, SQLite metadata and 25 subsequent hub revisions. RSS is a process-level reading after each dataset, which runs sequentially in the same process. Peak RSS includes preceding work.

At 100,000 entities, reading ten of 1,200 pending proposals took 0.575 / 0.761 ms. A repeated proposal took 0.085 / 0.122 ms. Reading the latest 20 of 26 revisions took 0.955 / 1.161 ms. Migration was measured on a pre-web brain containing a legacy note. The reopen measurement includes verifying the final revision and a full foreign-key check. A subprocess termination and an interrupted schema upgrade were separately tested for correctness.

## Query work and optimizations

At 10,000 entities, reference construction for three hits went from 2.100 / 2.614 to 0.656 / 0.789 ms. Reusing nested read transactions and batching evidence and visible conflict lookups reduced 17 SELECTs / 47 top-level statements to 2 / 4. The release still screens retrieved fields, checks source revisions and attaches only visible evidence.

Removing a redundant lookup on the FTS row ID reduced the common-term 10,000-entity median from 19.318 to 11.835 ms. Its measured p95 went from 21.355 to 24.140 ms. The 100,000-entity common-term result remains the largest retrieval cost. The query plan uses FTS5 followed by a row-ID lookup, indexed revision/evidence checks and a temporary sort for rank. Limiting the returned hits does not eliminate the cost of ranking a broad match.

At 100,000 entities the trace recorded 1 SELECT for rare FTS, 3 for typed neighbors, 3 for the measured walk, 2 for context and 3 for duplicate entity submission. The endpoint and receipt plans used the relationship and unique receipt indexes. A progress handler and explicit depth and result limits bound traversal work. Common-term FTS has its own scaling behavior.

## Integrated runtime

Both versions loaded identical sets of 1,000 explicit memories, including pins. M3 ordinary started without a web. The grounded run additionally seeded 1,000 scoped concepts and one retrievable claim. The synthetic adapter checked for the intended reference on every request. The runtime measured 200 durable interactions in one conversation after five warmups. Persistence pairs were timed separately. Columns show median / p95 unless a row specifies counts or bytes.

| Operation (ms) | M2 ordinary | M3 ordinary | M3 knowledge-grounded |
| --- | --- | --- | --- |
| Complete turn | 4.356 / 5.571 | 4.747 / 7.060 | 6.132 / 8.646 |
| Local reference retrieval | 0.362 / 0.517 | 0.378 / 0.573 | 0.839 / 1.132 |
| Final message assembly | 0.096 / 0.185 | 0.094 / 0.219 | 0.095 / 0.177 |
| Separate start/finish persistence pair | 2.666 / 2.998 | 3.468 / 3.902 | 3.838 / 4.266 |
| Provider calls / measured turns | 200 / 200 | 200 / 200 | 200 / 200 |
| Current RSS, start → end (KiB) | 19,892 → 20,000 | 20,024 → 20,228 | 21,504 → 21,588 |
| Peak RSS, start → end (KiB) | 19,892 → 20,000 | 20,024 → 20,228 | 21,504 → 21,588 |
| Closed brain DB (bytes) | 380,928 | 380,928 | 1,179,648 |

Fresh subprocess startup used two warmups and seven samples. Help measured 97.489 / 105.340 ms on M2, 115.088 / 123.879 ms on the first M3 build and 101.622 / 103.345 ms after deferring M3 CLI/session imports. Fresh status including initial DB creation measured 116.757 / 124.581, 132.707 / 140.423 and 119.991 / 125.791 ms respectively.

The earlier post-M2 report’s roughly 6.6 ms figure used a different query distribution. The same-fixture M2 run above is the direct comparison. Added provenance and disclosure checks contribute retrieval work for grounded turns. End-to-end time also includes SQLite writes and scheduling. These measurements establish local harness behavior only. GPU utilization, live model output quality, actual token rates, energy and Windows storage timing require deployment-specific measurements.
