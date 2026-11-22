## Done

| Task | Checkpoint | Started (CST) | Ended (CST) |
| --- | --- | --- | --- |
| T04 Usage ledger | `f3bb085` | 2026-11-22 08:47:49 | 2026-11-22 08:47:51 |
| T05 Rate limiter | `987071d` | 2026-11-22 08:48:08 | 2026-11-22 08:48:09 |
| T06 OpenAI-compatible provider | `4d2ac9f` | 2026-11-22 08:48:33 | 2026-11-22 08:48:36 |
| T07 Gateway routing and fallback | `bde129d` | 2026-11-22 08:48:58 | 2026-11-22 08:49:00 |

## Blocked

None.

## Test result

```text
150 passed in 0.68s
159 passed in 0.68s
191 passed in 1.97s
208 passed in 1.87s
```

Ruff and the Cassini size checker passed at each checkpoint.

## Deviations

Verified the delta hashes before importing it. Ran the 133-test baseline with the
four new files excluded after materializing the delta, and repeated it after
committing the baseline. The HTTP transport surfaces redirect statuses directly
so an authenticated request is never redirected.

## Questions for the architect

None.
