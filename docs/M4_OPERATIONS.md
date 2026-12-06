# Quasar local operations

M4 adds a foreground operations service and the `ops` command. The service registers only `math.multiply`, `knowledge.evidence` and `scratch.create_note`. A project is an exact namespace. Omitting `--project` selects the global namespace. The trusted local OS account owns the operational data directory. Commands assume that processes running under that account are trusted.

## Calculate without a model

Run from the checkout. Use a fresh 32-character lowercase hexadecimal request ID for each new action. Replace JOB with the ID printed by propose.

```sh
printf '%s\n' '{"a":12,"b":7}' | python -m cassini ops --project atlas propose math.multiply --request-id 0123456789abcdef0123456789abcdef
python -m cassini ops --project atlas submit JOB
python -m cassini ops --project atlas run JOB
python -m cassini ops --project atlas audit JOB
```

Evidence inspection uses the same flow with `knowledge.evidence` and a JSON object containing `entity`. The entity and its evidence must be in the selected scope. The action binds to the evidence snapshot. If that snapshot changes, propose again with a fresh request ID. The result cites recorded evidence and its revisions.

## Create a single private scratch note

Supply a JSON object with one `text` field to `ops --project atlas propose scratch.create_note --request-id REQUEST` on standard input. Text is limited to 2,048 UTF-8 bytes and checked by the same credential screening rules as other operational input. Use a private POSIX data directory owned by your account.

```sh
python -m cassini ops --project atlas approve JOB
python -m cassini ops --project atlas authorization JOB
python -m cassini ops --project atlas run JOB
```

The approval command renders the exact action in your controlling terminal and asks you to type its fresh challenge. Any other input rejects it. The preview expires after five minutes. The grant expires after five minutes and covers one attempt to create the displayed note in that project and database. Approval queues the action, and `run` performs the authorized write. A successful result includes a note ID and content hash. Routine status and audit omit note text. Explicit local `preview` displays the action input and should be used in a private terminal. Scratch notes stay in the operations store. Model context, memory and the Knowledge Web do not retrieve them. There are no note edit or delete operations.

Use `ops capabilities` and `ops describe CAPABILITY` to check availability. Windows scratch writes are disabled pending validated owner and file permissions. A shared or inadequately protected POSIX directory also disables writes.

## Stage a plan and inspect a job

`ops plan` reads structured JSON. `ops plan-model` reads one objective and uses a configured free `plan` role. Either path returns a draft with up to 16 ordered steps. `ops show-plan PLAN` lists the linked job states. `ops plan-receipt REQUEST` finds a draft or incomplete planning receipt by request ID. Use `ops cancel-plan PLAN` to close an incomplete planning receipt. A response that arrives afterward is discarded. That command does not stop a provider request already in flight. `ops stage PLAN STEP` explicitly resolves one step once its dependencies have verified results. The normal submit or approval flow applies to every job. Calculation steps can consume a prior calculation's typed integer result. There is no automatic execution or planning from ordinary chat. `ops learn-result JOB` explicitly submits a private, reviewable M3 proposal about a completed operation while omitting scratch note contents.

`ops jobs`, `ops status JOB`, `ops audit JOB`, `ops attempts JOB`, `ops recovery` and `ops diagnostics` inspect scoped operational state. For older entries use `--before` with the last returned job cursor or audit sequence. `ops cancel JOB` cancels before commit and preserves completed effects. `ops reconcile JOB` inspects an interrupted running attempt under the SQLite writer lock. If there is no committed effect, it marks the attempt interrupted and revokes the grant. If it cannot establish disposition, it records recovery required. Use a fresh request and fresh approval after proved nonexecution if recovery calls for another attempt. There is no automatic replay.

Close writers before a coordinated backup. Restore the three stores into a separate private data directory and inspect them before admitting new work. A copied conversations database has a different file identity, so its pending scratch grants cannot execute. Restoring bytes over the original live database is outside the supported restore flow.
