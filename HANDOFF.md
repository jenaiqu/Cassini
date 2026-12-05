## Done

Quasar post-M2 corrective pass on local `main`, starting at `c05f345`. T01–T26 remain DONE. T27–T33 are complete. Wall-clock times are December 5, 2026 in Central Standard Time.

| Task | Checkpoint | Start → end (CST) | Change and verified full suite |
| --- | --- | --- | --- |
| T27 | `b007677` | 15:56:46 → 15:57:24 | Protect assembled context against known configured credentials. 605 passed in 12.80s. |
| T28 | `e65d454` | 15:57:38 → 15:58:09 | Skip paid smoke targets before key lookup and dispatch. 607 passed in 12.15s. |
| T29 | `edffa2d` | 15:58:26 → 15:59:16 | Bypass ambient proxies for explicit loopback endpoints. 615 passed in 12.69s. |
| T30 | `ee2bc65` | 15:59:16 → 16:00:20 | Private new storage modes verified on Linux, including SQLite sidecars. 618 passed in 11.75s. |
| T31 | `582e53c` | 16:00:20 → 16:01:22 | Bound HTTP response reads and preserve incomplete-response handling. 626 passed in 12.76s. |
| T32 | `2e7fc57` | 16:01:22 → 16:02:45 | Count stored conversations using one validated header scan. 631 passed in 12.87s. |
| T33 | `924ff78` | 16:02:45 → 16:03:50 | Stream compact pin rows and keep running context size. 633 passed in 13.60s. |

See [Corrective acceptance and measurements](docs/POST_M2_CORRECTIVE_ACCEPTANCE.md) for each root cause, files, tests, results and limitations. The original review, baseline and plan are preserved.

## Blocked

None of the seven corrective tasks. Windows ACL enforcement and real model behavior remain unverified. M3 was not started.

## Test result

Integrated checks ran 16:04:43 → 16:04:59 CST.

```text
633 passed in 13.53s
All checks passed!
Compilation and all five offline CLI/diagnostic smoke checks passed
240 byte-identical rendered context blocks and 20 identical recall results
```

Both size checks exited zero. Existing tests, existing specs, the three frozen contract modules, the permission broker and SpendGuard are unchanged. This pass added seven specifications and seven regression files. Network verification used controlled loopback fixtures. No real credential file or inference service was accessed.

Comparable before → after medians from the same workspace:

| Metric | Before → after |
| --- | ---: |
| Status conversation SELECTs at 1,000 conversations | 1,001 → 1 |
| Status at 1,000 conversations | 11.08 → 4.07 ms |
| Rare-term block at 10,000 memories | 6.29 → 3.36 ms |
| Common-term block at 10,000 memories | 16.09 → 13.39 ms |
| Warm interaction | 6.57 → 6.63 ms |
| Stub calls | 200 / 200 → 200 / 200 turns |
| Final RSS / high-water | 22,176 / 22,296 → 22,016 / 22,036 KiB |

## Deviations

Status still validates stored headers, so it uses a single grouped header scan rather than a raw aggregate that would hide unsupported records. Existing data directory and DB modes are preserved. The HTTP limit is 8 MiB and an oversized reply is terminal for that submission so an alternate provider is not invoked after a possibly completed response. The before/after workload measures T32 and T33 with the correctness checkpoints present in both builds. Timing variation did not support an end-to-end speedup claim.

The size of the measured warm path did not justify separate resume-header, startup, or ranking changes. No new schema, dependencies, tool execution or paid-routing override were added.

## Questions for the architect

- Validate ACL inheritance and existing paths on the supported Windows versions before publishing a cross-platform privacy claim.
- Keep live inference verification and strict paid pre-call authorization as separately approved work.

**QUASAR FOUNDATION REACCEPTED WITH DOCUMENTED LIMITATIONS**
