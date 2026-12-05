## Done

- T20 Runtime records and lifecycle protocol: `a675e7c`.
- T21 Versioned conversation events and bounded history: `50484fb`.
- T22 Context capacity and assembly: `0f22609`.
- T23 Scoped memory integration: `32bf41d`.
- T24 Free-only runtime lifecycle: `da6341c`.
- T25 Permanent CLI: `e08e02d`.
- T26 Runtime acceptance and documentation: `01fc5da`.

`python -m cassini --help` is the entry point. `README.md` explains paths,
configuration, ask/chat, conversation resumption, memory and administration.
The runtime saves the user's turn, adds scoped memory and complete recent
dialogue, routes through Gateway, and records the result. An unreadable or
unwritable store surfaces a failure or warning. Failed accounting is visible
separately, and generated replies survive outcome-storage errors.

## Blocked

None for M2. M2 INTELLIGENCE RUNTIME ACCEPTED WITH DOCUMENTED LIMITATIONS.

## Test result

```text
Baseline: 588 passed in 8.77s
Final: 601 passed in 12.94s
T26 focused: 5 passed in 2.29s
```

Ruff, size checks for cassini and tools, Python compilation for cassini, tools
and tests, and CLI help/version passed. Acceptance ran CLI ask/resume and
runtime failover against controlled loopback HTTP. No live cloud or local
model was used. Existing tests, frozen contracts and the permission broker
were preserved.

## Deviations

The CLI uses a documented Python module entry point. Context limits use
approximate character-based estimates without arbitrary message splitting.
The conversation event header versions the format without adding a table.
A normal completed turn appends two conversation events and records one
usage row. A new conversation first appends one header event. Acceptance
caught missing per-interaction ledger error visibility, now covered by a
regression test. The CLI also filters terminal control characters in text
output, while retaining the stored reply.

On Linux x86_64, Python 3.12.14, median cold status was 130.41 ms (five fresh
processes and data directories). Over 100 warm interactions, median local
turn time including writes was 5.71 ms, context assembly 0.082 ms, and
memory retrieval 0.175 ms. RSS high-water readings were 17,924 KiB before
and 18,564 KiB after the loop. The stub received 100 calls for 100 turns.
Administrative commands do not call inference.

## Questions for the architect

- Verify live providers separately using the intended model configuration.
- The current runtime is sequential per conversation. Replaying an incomplete
  turn is a new submission and cannot guarantee exactly-once provider execution.
- Before paid routing or executable tools, approve strict pre-call spending
  authorization and permission checks on resolved arguments. Before automatic
  learning, agree on what qualifies as validated long-term knowledge.
