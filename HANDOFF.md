## Done

- T14 (`437f56e`), 2026-12-05 15:15:30–15:16:33 CST. Explicit loopback-only
  keyless providers, per-provider request timeouts, and estimated context
  limits per role target. The smoke CLI propagates credentials and timeout.
- Corrective audit (`7eb03bb`). P0: project and tag normalization masked
  case-sensitive credential patterns before storage. Check raw metadata too.
  P0: NaN defeated spend comparisons and nonfinite costs could corrupt
  accounting. Deny invalid caps and reject invalid costs before recording.
  Both reproduced before the fix in `tests/test_infrastructure_regressions.py`
  (10 failed, 1 passed), and all 11 cases passed after the fix.
- Recall optimization (`0c29246`). Stop iterating matches at 32 distinct
  non-stopwords. Same outputs in the focused regression and benchmark.
  On 100,001 distinct words, regex matches processed fell from 100,001 to 32,
  and the median of five runs of three calls fell from 43.71 to 0.44 ms/call.
  The query is still casefolded in full and duplicate-heavy inputs may scan
  past 32 matches.

## Blocked

No implementation blockers. MODEL INFRASTRUCTURE ACCEPTED WITH DOCUMENTED LIMITATIONS.

## Test result

```text
Baseline: 556 passed in 9.16s
T14: 577 passed in 10.03s
Final: 588 passed in 9.26s
```

Ruff, both size checks (cassini and tools), and compileall (cassini, tools and
tests) passed. T14 uses controlled loopback HTTP for authenticated and keyless
requests, context fallback, cooldown and ledger reopening, and verifies CLI
timeout propagation with a stub adapter. The full suite also includes spend
and permission decisions, the event log, and memory restart coverage.
No live inference calls were made. Existing tests and frozen contracts match
the original checkout.

## Deviations

T14 uses the TOML key `request_timeout` while the adapter-facing property is
`timeout`. The existing T10 test explicitly rejects a plain `timeout` key.
The context cap uses the existing approximate estimate, with completion
capacity included and message framing omitted.

## Questions for the architect

- The existing paid flow checks a zero-cost estimate and bills after the call.
  The T07 test explicitly permits one call to cross the configured cap.
  If the runtime needs a strict pre-call ceiling, approve reservation or a
  worst-case pricing contract before enabling paid routing there.
- The broker still relies on tool declarations, as documented by T19. Agree
  on checks for resolved arguments and untrusted tools before wiring runtime
  tool execution. Runtime design and implementation were outside this pass.
