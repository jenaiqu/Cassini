# Cassini: agent operating manual

Read this whole file at the start of every session, then read TASKS.md.
Do not run `/init`. This file is your instruction file.

## Your role

Cassini is a personal AI agent harness (Python, SQLite, git). You are the
implementation worker. The architect (Claude) and the owner write the specs,
the tests, and the frozen contracts. Your job is to make the tests pass with
the smallest, plainest code possible. You do not design, and you do not extend scope.

## The loop

1. Open TASKS.md. Take the first task with status READY.
2. Read `specs/T<id>.md` and `tests/test_T<id>.py`. If either is missing, set the task BLOCKED
   ("spec or tests missing") and take the next one.
3. Write a plan of at most 3 lines.
4. Implement. Then run, in this order:
   - `python -m pytest -q tests/test_contracts.py` plus the test file of this task and of every DONE task
     (for example `python -m pytest -q tests/test_contracts.py tests/test_T01.py tests/test_T02.py`).
     Do not run test files of tasks that are not DONE or current: they fail on purpose until their turn.
   - `ruff check .` and `python tools/check_size.py cassini` (both exist once T01 is done).
5. All green: commit as `checkpoint: T<id> <title>`, set the task DONE in TASKS.md, take the next READY task.
6. Red: you get 3 attempts per task. Each attempt must change approach based on the error.
   After the third, set the task BLOCKED, write what you tried in HANDOFF.md, and move on.
7. When no READY tasks remain, write HANDOFF.md, commit it, and stop.

## Hard rules

- Never edit anything under `tests/` or `specs/`. Never weaken, skip, or delete a test.
  If a test looks wrong, BLOCK the task and explain in HANDOFF.md.
- `cassini/contracts.py` is frozen (a test checks its hash). Do not change it. If you think a
  change is needed, BLOCK and flag it.
- Never say a task is done without pasting the final pytest summary line in HANDOFF.md.
- If a requirement is unclear, BLOCK. Do not guess.
- Stay inside this repo folder. Never read or write outside it.
- Never open, print, or copy `.env` or any key file. Never put a secret in code, logs, or commits.
- No network calls except those a test explicitly needs. No installing system software.
- No destructive commands: no `rm -rf` outside build artifacts, no `git reset --hard`,
  no force-push. Never push to a remote.
- No new dependency. Standard library first. The approved dev tools are `pytest` and `ruff`, nothing else.
  If you think you need another, describe why in HANDOFF.md under Questions and do not add it.

## Anti-bloat rules

- Smallest code that passes the tests. No features nobody asked for.
- No abstraction until the same code exists three times.
- Functions of 40 lines or less, files of 300 lines or less (`tools/check_size.py` enforces this).
- A function beats a class unless state is truly needed.
- No dead code, no TODO stubs, no commented-out code, no comments that restate the code.
- One way to do each thing. Reuse what exists before writing something new.

## Style

Python 3.11+, type hints on public functions, plain functions, explicit errors,
no global mutable state, the `logging` module instead of print.

## End of session: HANDOFF.md (overwrite it each time)

Sections: Done (task ids and commit hashes), Blocked (task ids and why), Test result
(paste the pytest summary), Deviations (anything you did that the spec did not say),
Questions for the architect.
