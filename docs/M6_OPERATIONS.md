# Local background operations

Start with `python -m cassini background --help`. Run with the same private data directory as the mission. A schedule uses an existing exact project, active mission, current standing grant and executable child objective.

| Command | Effect |
| --- | --- |
| `background status` | Show opt-in, pause, profile and worker lease. |
| `background enable` | Prompt for local terminal consent to allow an automatic launcher invocation. Default is disabled. This changes Quasar's SQLite policy only. |
| `background disable` | Deny future automatic launcher invocations. Use stop to end a current worker. |
| `background start --once` | Claim a lease, inspect or process at most one scheduled slice, then release. Omit once for bounded polling until stopped. |
| `background start --automatic` | Entry point for a future owner-installed host launcher. The local opt-in must already be set. |
| `background pause`, `resume`, `stop` | Invalidate the current worker lease or clear the paused flag for a new worker. These controls do not widen grants. |
| `background enqueue PROJECT MISSION GRANT CHILD` | Schedule one existing child. Optional duration bounds its eligibility from admission. |
| `background inspect PROJECT SCHEDULE` | See scoped disposition and linked M4 job ID. |
| `background cancel PROJECT SCHEDULE` | Cancel pending work. Preserve a committed receipt. Started or unknown work requires reconciliation. |
| `background retry PROJECT SCHEDULE` | Recheck a blocked schedule under its current grant. A started or failed operation still needs M4 inspection. |
| `background scan PROJECT MISSION GRANT` | Inspect one exact evidence resource and commit its diagnostic findings and cursor together. |
| `background findings PROJECT MISSION` | Read the latest findings with evidence revision references. |

Idle, Balanced and Performance change the polling interval to 30, 10 or 3 seconds. Each worker processes at most one deterministic or read-only slice per tick. The disk floor is 64 MiB. Interactive work using the same runtime takes priority. The current worker performs zero inference. Take care to preserve the data directory's privacy when configuring a launcher.

## Controlled experiment

Use `background experiment PROJECT MISSION GRANT CHILD` with a JSON object such as `{"label":"Confirm the fixture product","expected":42,"timeout_seconds":10}` on standard input. The child must already be authorized for the existing multiplication capability. Registration records a specification. Use regular scheduled or foreground M4 execution, then `background evaluate PROJECT MISSION EXPERIMENT` to compare its verified receipt to the declared oracle. `experiment-status` inspects it and `cancel-experiment` prevents pending evaluation. Cancelling the experiment record does not cancel an independently scheduled M4 job. Use the schedule or operation controls for that action.

Software execution, OS startup installation, Windows deployment and multi-process inference prioritization remain outside the verified implementation. [Acceptance and remaining work](M6_ACCEPTANCE.md)

## Completion controls

On supported Linux desktops, `startup-status` reports the per-user XDG entry. After `enable`, `install-startup` separately requests owner confirmation for an actual entry. `remove-startup` requests confirmation to remove the matching entry. A conflicting entry is preserved. Use the same data and configuration paths for each call. No OS registration was performed outside isolated tests. Windows fails closed pending its private-storage, owner-confirmation and lifecycle gates.

`background research PROJECT MISSION GRANT PRIMARY_OBJECTIVE` registers a duration-bounded session over the primary objective's existing children. Background ticks choose dependency-ready children and reuse the same M4 executor. `research-status PROJECT SESSION` reports a checkpoint of verified job IDs and observed state. `research-cancel PROJECT SESSION` stops future work and retains verified receipts. Inspect failed or uncertain linked work through M4. Reopen the worker to continue an eligible active session. A queued evidence inspection with changed binding is revised under the current grant before a replacement job runs.

`maintenance-enable PROJECT MISSION GRANT` enables one evidence inspection per idle tick. The cursor restarts after a five-minute delay at the end of a scan. Findings are deduplicated by snapshot fingerprint and changes preserve prior revision findings. `maintenance-cancel PROJECT MISSION GRANT` disables the recurring scan. Existing `findings` exposes the history.

On private POSIX storage, interactive chat and extraction hold shared per-directory reservations. A new background tick needs an exclusive reservation. The OS releases a process's reservation when that process exits. Work already in a short background slice can finish before a new foreground request obtains its reservation.

## Windows workstation acceptance

Keep deployment gated. On a disposable Windows account, run `python -m pytest -q tests/test_windows_platform.py tests/test_windows_recovery_drill.py` to exercise the native telemetry and ACL reader, the registry mock and the SQLite restore drill. The registry tests write only to an in-memory fake.

Use `cassini.windows_storage.private_path` with the expected operator SID to inspect each disposable directory and file. The diagnostic accepts only ordinary allow entries for the expected owner, SYSTEM and local Administrators and requires a protected DACL on the inspected directory. Independently confirm effective access denial from an unrelated account. Inspect the persistent databases, live SQLite sidecars, backup and restore outputs, provider credential locations and temporary files while they exist. Use synthetic credentials and record access outcomes without copying credential contents.

For the restore drill, close writers across all three stores before backup, record snapshot checksums and restore into a new private destination. Run SQLite integrity and foreign-key checks before opening the copy for inspection. Compare checkpoints, receipts and audit, and arrange fresh authority only after reconciling uncertain attempts. Follow the same pattern for process termination at job linkage and claim after the Windows reservation and privacy gates have been validated. Production startup settings and the working database are outside the fixture.

### Final campaign commands

On an authorized private local profile, run `quasar background research-discover PROJECT MISSION GRANT REQUEST` to discover one unresolved issue within approved evidence. Use a stable request ID for replay. To run a prebuilt multi-step objective, use `quasar background research PROJECT MISSION GRANT OBJECTIVE`. `research-status PROJECT SESSION` reports verified observations and their receipts. Entity revisions and reference counts describe recorded evidence. They do not validate the claim itself.

On a disposable Windows host, run the following from the checkout. Record the Windows build, Python and SQLite versions, the run identity and test outcomes.

```powershell
python -m pytest -q tests/test_windows_platform.py tests/test_windows_recovery_drill.py tests/test_windows_acceptance_campaign.py -rs
```

For `test_native_private_restore_and_live_sidecars`, set `QUASAR_WINDOWS_DISPOSABLE_ROOT` to an already-provisioned private test directory and `QUASAR_WINDOWS_OWNER_SID` to the disposable owner SID. Confirm the root is local and contains no production data. For `test_native_unrelated_identity_is_denied`, have the authorized test operator set `QUASAR_WINDOWS_DENIED_FIXTURE` to an absolute, existing synthetic file under the disposable root and run that single test under an unrelated unprivileged local account. Repeat for representative database, configuration and backup fixtures, and for a sidecar while it exists. Record missing paths and sharing errors separately from access denial.

The registry test creates and removes only a random disposable key outside the Windows Run path. The Windows process test terminates its own fixture with an open SQLite write transaction. A separate, owner-approved workstation drill is still needed for actual sign-in startup, worker fencing and grant continuity after restore, and cross-process resource reservation cleanup. Leave deployment gated until that evidence is reviewed.
