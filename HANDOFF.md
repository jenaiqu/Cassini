## Done

- Contracts v2 baseline: `91d3f41`.
- T12 Provider adapter hardening + smoke probe: `54582e3`.
  Started 2026-11-28 15:49:15 CST and ended 2026-11-28 15:49:29 CST.

## Blocked

T13. Reviewed and blocked at 2026-11-28 15:49:42 CST. The spec requires stopping when existing tests contradict the new behavior.
No T13 implementation changes were made.

## Test result

```text
242 passed in 5.86s
275 passed in 7.41s
```

The first run verified contracts v2 against the existing suite. The second ran
T12 and every completed task. Ruff and both size checks passed. The smoke
command's help ran successfully.

## Deviations

The smoke CLI reads `cassini.toml` from the current directory because the spec
leaves the config filename open. It probes all configured roles by default.
No live provider was called.

## Questions for the architect

- `tests/test_T07.py::test_non_retryable_error_is_raised_without_failover`
  expects a 401 to raise immediately and for the next target to remain untouched.
  T13 requires failover with reason `auth_failed`.
- `tests/test_T07.py::test_all_targets_failing_raises_with_the_attempts`
  expects `retry_after is None` after a 429 with no hint. T13 requires using
  the default 30-second cooldown in the reported wait.
- The current config cannot describe a keyless provider for the smoke CLI.
  The adapter accepts a keyless provider directly. T14 covers the config change.
