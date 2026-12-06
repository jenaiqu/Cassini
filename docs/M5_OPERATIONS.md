# Foreground missions

Run `python -m cassini mission --help`. Choose an existing exact project scope with `mission --project atlas` before the action. The CLI starts and stops in the foreground. It uses the same operational SQLite store and executor as M4.

Send a mission proposal to `create` as UTF-8 JSON on standard input.

```json
{"purpose":"Check the local fixture","criteria":"One verified arithmetic result","scope":[{"cap":"math.multiply","args":{"a":6,"b":7}}]}
```

Use the returned mission ID with `approve MISSION` in the private local terminal. The preview displays purpose, exact workload, project, identity, executable effects, UTC expiration and the admission safeguards. Type the displayed one-time challenge. `renew MISSION GRANT` replaces the named grant after a fresh preview and approval. The default interval is 30 days. Use `--days` for a shorter interval. `revoke MISSION GRANT` invalidates that grant immediately for later admissions, claims and completions. `suspend` halts eligibility at mission level. `resume` restores active state subject to grant and job checks. `retire` permanently revokes the mission. These administrative changes operate under the trusted local profile.

Use `generate MISSION GRANT REQUEST_ID` with a fresh 32-character lowercase hex ID. The baseline decomposer produces one primary objective and dependent steps from the approved workload. Optionally add `--plan PLAN_ID` to adopt a validated M4 draft within the exact approved workload. Do not stage that same plan separately through M4 if you intend it to run under mission authority. This operation has no model call and does not dispatch. Run `advance MISSION GRANT OBJECTIVE` with a primary objective ID to select a ready child, or a child ID to request that step. One call handles one job. M4 verifies each result. The mission view reports verified steps and an aggregate for their primary objective. The operator interprets those results against the mission's stated success criteria.

Use `inspect MISSION progress` for prerequisites and job states. Replace progress with grants, audit, research or checkpoints for paged views. Use `history OBJECTIVE` as the inspection view for plan revisions. `depend MISSION CHILD PREREQUISITE` validates graph edits before admission. `revise MISSION CHILD EXPECTED_VERSION` reads JSON with `entry` and `reason`. It rejects changes that escape scope or leave admitted work unresolved. `retain MISSION OBJECTIVE` reads JSON with `kind`, `body` and `refs`. A reference contains the exact project knowledge ID and revision. Findings remain qualified mission records.

Use `checkpoint MISSION` and `inspect MISSION restore CHECKPOINT` for a durable historical view. Resumption uses the live job and authority state. A checkpoint is evidence of progress. `cancel MISSION OBJECTIVE` cancels future work for the objective and its children. Use existing M4 operation inspection and reconciliation for a started attempt. Completed effects keep their receipts. Running an old job after grant renewal cannot substitute the new grant. Reconcile or cancel the old job before revising it. Copied-file restore requires new owner authority because standing grants bind to the approved database file identity.

Mission execution supports arithmetic and exact project evidence inspection. Scratch remains a separate exact-action owner flow. Production standing grants require private POSIX storage and a controlling terminal pending Windows validation.

## Discover and adapt

Run `discover MISSION GRANT REQUEST_ID` to find one new objective from the current Knowledge Web and retained research. Discovery checks only evidence IDs in the approved manifest. It skips retracted targets and selects unresolved gaps by count and stable ID. A recent research gap can make a target eligible when it cites the current entity revision. Research text itself supplies neither an action nor an authority decision. The resulting objective holds the observed revision and evidence fingerprint. Use the same request ID when retrying a submitted discovery.

Use `repair MISSION GRANT CHILD` to let Quasar determine whether a plan revision is needed. It can refresh stale evidence, record changed prerequisites once they are satisfied, or revise after an attempt proved it had no effect. A stale queued job is cancelled in the same transaction that records the new version. A blocked prerequisite stays in the graph. In-flight or uncertain work returns `reconciliation_required` and needs M4 inspection. There are at most two automatic repairs for confirmed no-effect attempts per objective. This is a failure-loop safeguard, separate from standing-grant usage.

`advance MISSION GRANT CHILD --adapt` performs those checks and advances one eligible child. The same M4 grant and action checks still run at admission, claim and completion. Completed receipts and prior plan versions remain in history.

## Confirm project decisions

Send this JSON shape to `confirm-decision` under the exact project:

```json
{"statement":"Keep the calibration method","rationale":"Reviewed the source revision","refs":[{"id":"REPLACE_WITH_SOURCE_ID","revision":1}],"previous":null}
```

Use the actual Knowledge Web entity ID. Confirm the displayed decision in a private local terminal. To supersede a decision, set `previous` to the current decision ID. If another operator supersedes it while the prompt is open, the older prompt cannot commit. `decisions` shows newest first and supports `--before SEQUENCE`. Both decisions remain visible with source revisions and the owner identity. A decision does not modify mission scope or issue a grant.
