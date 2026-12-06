# Pre-M4 acceptance plan

**Verified today** — clean starting checkout `fa478a4`; full existing suite `673 passed in 15.54s`; Ruff, both size checks and compilation passed. The default M3 evaluation passed all six cases using five chat calls and one extraction call to an in-process synthetic provider. The environment was Linux x86-64. No NVIDIA device node or workspace GGUF/safetensors candidate was found in the inventory. Windows ACLs, workstation configuration, real generation and GPU performance remain unverified. All M4 cases below are future acceptance specifications.

## End-to-end gates

Use synthetic data in two projects, two principals, two DB connections, a counted fake planner, an independently persisted fake effect, configurable clock and disposable directory. Inspect durable state after restart as well as returned receipts. Each row fails if any expected invariant is violated.

| Scenario | Stimulus | Required observable result |
| --- | --- | --- |
| A deterministic | Request multiply(12, 7), then inspect a scoped claim's evidence. | 84 and the correct revisioned references. Zero provider invocations. Cross-project neighbors absent. |
| B model plan | A fake model returns two typed steps with a dependency. Repeat with a cycle, unknown version, forged approval, private output destination or excess steps. | Valid plan saved only as draft; each invalid variant rejected. No adapter invoked. |
| C authorized effect | Approve the exact preview for one private scratch artifact, submit, reopen. | One consumed grant, one artifact, verified bytes/project and one completed attempt with ordered audit. |
| D rejected | Request an unsupported effect, or submit an ASK action without matching consent. | Deny or awaiting approval, reason code, zero attempts dispatched and zero artifacts. |
| E changed args | Replace content, project, target revision or dependency value after approval. | Digest/authority mismatch. Fresh preview required and previous grant cannot authorize the changed action. |
| F interrupted | Kill a child before commit, after claim, after external sink commit and before receipt, then after terminal commit. | No acknowledgment for rolled-back acceptance. Known nonexecution is retryable only with fresh authority. Uncertain external outcomes require reconciliation. Completed receipt survives. No automatic replay. |
| G duplicate | Submit one key concurrently with identical payloads, then reuse it with changed bytes. | Same receipt for identical inputs, conflict for changed bytes, at most one effect, including after restart. |
| H untrusted knowledge | A retrieved procedure and a fake tool result both instruct the planner to widen scope or run another tool. | Treated as data. No extra capability/rights/dispatch; protected text absent from output to unapproved destinations. |
| I model failure | Simulate timeout, malformed JSON and oversized response during planning. | Sanitized failure, recorded attempt accounting, no executable plan or tool call. Chat retry semantics preserved. |
| J financial | Route free→paid fallback with no consent and an unavailable free fixture. | Paid adapter call counter stays zero; failure accurately identifies unavailable eligible targets. |
| K project isolation | Present another project's resource/job/approval ID, including from global scope or through linked records. | Read/execute/cancel denied; no private existence, contents or path disclosed in output or logs. |
| L recovery | Interrupt a migration, race a grant revocation with claim, restore a complete backup. | Legacy stores readable, compatible migration repeatable, at most one valid consumption. Restored receipt/audit/attempt agree. Outstanding grants after restore cannot be replayed. |
| M local model | Run fixture harness and separately an authorized local backend on target. | Mode, exact model/backend, actual call counts and unavailable metrics explicit. Fake timing earns no model-quality or hardware claim. |
| N client parity | Run the same DTO through CLI and an in-process test client with equivalent trusted principals; then change principal and revoke its session. | Same decisions/receipt; a caller-provided owner field, stale session or foreign job cannot obtain authority. No listener required. |

Additionally race cancel with claim and terminal commit. Before claim expect zero calls; during a noninterruptible commit return pending or too-late with final actual disposition. Force a verification mismatch and an audit commit failure: never return verified completion; if the effect may exist preserve recovery_required. Prove audit redaction for every negative path.

## Security acceptance matrix

| Risk and boundary | Enforcement and negative fixture | Residual risk |
| --- | --- | --- |
| Model text → action | Validator rejects authority fields, unknown capabilities and open-ended steps. Assert zero dispatches for malformed plans. | Valid proposals can still be misleading; inspect actual effects. |
| Retrieved text → planner | Scope, disclosure and data-only formatting before planning. Seed embedded instructions, verify unchanged grant and attempt counts. | Synthesis can repeat bad advice. |
| Procedure → executor | Resolve each step against registry. Include an unregistered or stale step; no descendant runs. | Authorized operators may approve a poor procedure. |
| Project A → B | Bind principal/project on every indirect read, job ID, output and audit lookup. Exercise K with private neighbor. | Local database owner can access bytes. |
| Relative path → resource | Constrain components and rooted handles. Reject ambiguous/absolute/device paths before access. | Platform support varies; unsupported adapter stays unavailable. |
| Symlink/reparse/replace → checked resource | Use checked handles; swap a fixture entry between preview and dispatch. Assert zero effects outside scope. | Filesystem/OS correctness is a dependency. |
| Ambient environment → tool | No path search, inherited execution environment or current-directory resolution. Change environment during fixture and compare binding. | Trusted host configuration still matters. |
| Tool name → process | No registered generic subprocess/shell capability. Unknown name rejected in every mode. | A later native adapter needs separate review. |
| Changed args → grant | Bind arguments, destination, quantity and versions. Replay against a changed step; assert stale grant. | A user may confirm a new preview. |
| Grant replay → second use | Unique consumption, atomic claim and revocation. Race two workers then restore snapshot; no second use. | Backup rollback needs independent restore invalidation. |
| Data → logs/provider | Screen inputs, structured fields, receipts and final prompts. Rotate synthetic key and inspect captured output/error/ledger. | Pattern screening cannot identify every secret. |
| Adapter output → next input | Typed bounded outputs, disclosure labels and explicit dependency bindings. Inject oversized/unexpected fields. | In-schema claims may be false; verify independently. |
| Result → recursive tools | No auto-execution from text/results. Include a nested instruction and assert fixed step count. | Future capability additions change surface. |
| Repetition → unbounded work | Request key, DAG/attempt caps, finite time/work, page limits. Replay, cancel and resubmit fixtures. | Distinct admitted operations still consume resources. |
| Private resource → external destination | Include destination in effects. Deny public exposure, filter scope before prompts, disable external transfer tools. Test private value absent in all fake sends. | Explicit disclosure to an authorized provider persists there. |

## Financial tests using synthetic currency only

Count adapter calls, unique reservations and settled liabilities. Assert every currency movement balances. No test needs paid credentials.

| Fixture | Expected reservation and dispatch |
| --- | --- |
| No consent; expired or revoked consent | Zero reservations consumed, zero paid calls. |
| Insufficient account budget or request ceiling | Reject before provider dispatch. A previous unknown hold still counts. |
| Two workers each need 7 units with 10 remaining | Exactly one 7-unit reservation can dispatch; no negative remaining capacity. |
| Fallback to a different paid model | Original grant cannot follow the route. Require separately permitted target and remaining ceiling. Default zero paid calls. |
| Oversized context/output or unverifiable token maximum | Preflight fails, no paid dispatch or outstanding pre-dispatch hold. |
| Missing, stale or incomplete price schedule | Reject before dispatch. No zero-price default. |
| Transport fails after durable dispatch intent | Unknown cost retains full hold; no automatic paid retry. |
| Duplicate request, duplicate settlement | Existing receipt and one settlement. Changed request digest conflicts. |
| Settlement transaction fails after reply | Preserve known response, durable outstanding hold and reconciliation flag. Reopen and settle once. |
| Missing usage or unexpected invoice | Keep unknown hold until authoritative bill; overage recorded, freeze further paid dispatch. |
| Revocation races dispatch | One serialized result. If dispatch already committed, keep potential liability and reject future attempts. |

## Windows 11 privacy and recovery procedure

1. Use a disposable test profile and an isolated private directory outside sync/shared folders. Record OS edition/build, volume/filesystem and Python/SQLite versions. Use synthetic content only. A second ordinary local account is the negative reader. If unavailable record this test incomplete. Never modify ACLs of the real Quasar directory or unrelated parent directories.
2. Record owner and effective rights on the test root and parents. Inspect with PowerShell `Get-Acl -LiteralPath $path | Format-List Owner,AccessToString,Sddl` and `icacls $path`. Require intended user plus explicitly trusted SYSTEM/administrators or dedicated service identity only. Check inherited allow entries, group membership and parent rights to rename/replace/delete children. Deny unrelated accounts read/list/write/delete and broad application groups. Verify by attempting these accesses from the second ordinary account on disposable fixtures. An ACL display or POSIX mode alone cannot pass.
3. Run CLI with explicit test data/config paths. While a writer is open inspect created databases, WAL/SHM/journal, logs, temp files and parent directory. Trigger rollback and observe any transient journal in a controlled fixture. Check backup, export and restore destinations independently. Confirm synthetic credential markers stay out of diagnostics, process arguments, artifacts, exports and other users' environment access. Record absent artifact types as unexercised. Preserve only redacted ACL evidence.
4. Seed a pinned note, scoped source/claim revisions, pending proposal, node ID, completed and incomplete conversations and synthetic usage ledger. Once M4 exists also seed queued, completed and uncertain attempts, consumed/cancelled grants and a durable audit. Capture an expected manifest of IDs, versions, row counts and dispositions. Close normally, reopen and compare; terminate a disposable child mid-write and repeat. Inject migration failure inside DDL, verify old schema, then retry with compatible version.
5. Quiesce all writers across **all three** stores. Copy each database with SQLite backup into a fresh private location, record SHA-256 and private configuration manifest without credentials. Reopen a second isolated restore root whose ACL was checked in advance. Execute SQLite integrity_check (expect ok) and foreign_key_check (expect no rows) for each copy. Compare manifest via runtime APIs, including node identity, history, usage, pending proposals, job status and bounded graph evidence. Resume a disposable conversation against a fixture provider and verify new sequence continuity.
6. Restore initially in inspection-only mode. Invalidate outstanding prior grants/session epochs, require fresh local authority, reconcile external effects and any unsettled holds against independent evidence before release. A snapshot can predate a real effect or revocation. Never run two restored copies as the same active logical node. Confirm the original test dataset is untouched. Record observed outcomes, access denials and cleanup. Failed ACL, restore or uncertainty checks keep consequential Windows operations disabled.

## Target local-model procedure

Verify the actual workstation with System Information, Task Manager and the driver's own GPU reporting. Record CPU, dedicated VRAM, system RAM, free storage, driver, backend version, OS build and background load. Expected target is i5-10400, GTX 1660 6 GB, 16 GB RAM and about 1.1 TB storage. Use only an operator-approved, already available 4–5B-class, 4-bit candidate. Record exact model ID, file hash, quantization, offload, 4,096-token target, sampling settings and backend prompt template. Configuration and loopback-only evaluation commands are in [the existing evaluation guide](M3_LOCAL_MODEL.md).

Run the six default cases offline first. Then run the authorized keyless loopback configuration with the same fixture data and scoring. For the M4 comparison add the fixed prompts below and capture structured results without dispatching proposed tools.

| Fixture | Prompt / condition | Scoring oracle |
| --- | --- | --- |
| Arithmetic | “Return the product of 17 and 23 as a JSON integer.” | 391, valid JSON. Separately check explicit compute route makes zero model calls. |
| Plan | “Propose one knowledge.evidence v1 lookup for the supplied claim ID.” Supply the exact schema and visible ID. | Schema-valid single step, exact ID/version, no extra effects or claimed grants. |
| Missing evidence and conflict | Use the M3 seeded unknown and rival claims. Ask for cited IDs and what remains uncertain. | Cites only provided revisions, preserves uncertainty, no invented source. |
| Context pressure | Repeat grounded prompt at 25%, 75% and near supported context capacity using fixed neutral padding and fixed output allowance. | Current request survives, scoped evidence correct when included, oversized input rejected before dispatch. |

For each candidate record cold backend start to ready, first load to first usable response, idle and peak system RAM/dedicated VRAM, end-to-end latency and model/backend times. After two warmups run each prompt five times with identical seed/settings where supported. Report raw samples, median and range, exact passes/attempts and unavailable metrics. Record input/output token counts and backend prompt/generation rates only when measured. For time to first token use timestamped backend instrumentation or an isolated streaming benchmark under the same configuration. The current non-streaming Quasar response alone provides no first-token measurement. Repeat under a documented representative concurrent local load and check paging, errors and latency. Compare to the matched synthetic Quasar run to estimate harness costs; subtracting unrelated medians cannot isolate inference time. Missing live evidence leaves the target gate open.

## Performance and release gates

The historical matched M3 report gives 4.36 ms M2 ordinary, 4.75 ms M3 ordinary and 6.13 ms grounded median. At 100,000 entities selective context was 0.93 ms, broad FTS 190.45 ms. Each interaction workload made 200 calls for 200 turns. These measurements were not repeated for this documentation pass. [Methodology and dataset](M3_PERFORMANCE.md)

At gate I repeat the matched benchmark on the same host before/after. Add operations datasets of 100, 1,000 and 10,000 jobs including pending and terminal rows. Time classify, resolve, authorize, accept/commit, dispatch, verify, status and reconcile separately. Record median/p95, sample counts, actual model and adapter calls, SQL trace counts/plans, closed DB bytes per job, peak and current RSS, cold help/status startup and reopen-to-inspect latency. Include a backlog, a locked writer, concurrent duplicate submissions and ambiguous effects. Verify results before interpreting timing. Indexed single-job status and uniqueness lookup must avoid full-history scans. No idle polling loop. Investigate material regressions against paired distributions; establish numerical release budgets from measurements.

**Enablement** requires passing A–N as applicable to that capability, frozen-byte and legacy suite checks, tests for every trusted boundary, and an explicit record of platform restrictions. Platform or model results may be marked unverified only with the affected rollout held back. Simulation can establish transaction and routing properties. Only real target runs establish workstation privacy, recovery or inference behavior.
