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
