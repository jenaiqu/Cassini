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
