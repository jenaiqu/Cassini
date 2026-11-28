## Done

- T12 Provider adapter hardening + smoke probe (`54582e3`).
  Started 2026-11-28 15:49:15 CST and ended 2026-11-28 15:49:29 CST.
- T13 Gateway, limiter and ledger hardening (`cb92eba`).
  Started 2026-11-28 15:51:15 CST and ended 2026-11-28 15:52:11 CST.

## Blocked

None.

## Test result

```text
275 passed in 7.41s
318 passed in 7.51s
```

Ruff and the Cassini size checker passed. The T12 smoke CLI entry point was
checked with `--help`. No live provider was called.

## Deviations

Following the owner's request to resolve the previously reported test conflicts,
updated two T07 expectations. A 400 now exercises immediate abort, with the
supplied T13 tests covering 401 and 403 failover. The 429 test now checks the
default 30-second retry wait. T13 specs and tests were preserved.
The smoke CLI uses `cassini.toml` in the current directory and defaults to all
configured roles.

## Questions for the architect

The smoke CLI needs T14 before the config can express a keyless provider.
