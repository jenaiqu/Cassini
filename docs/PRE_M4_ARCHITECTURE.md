# Pre-M4 operational architecture

The baseline is clean local main at `fa478a4`. T01–T78 are recorded complete. This pass reproduced 673 passing tests in 15.54 seconds. The following contracts are proposed. The implementation roadmap, test oracles and decision register are companion documents.

## Existing owners

| Source | Current behavior and M4 integration |
| --- | --- |
| runtime.Quasar and runtime_contracts | Opens three stores and serializes submissions per instance. Persists a turn before inference and can return a reply after a persistence error. Add an operations service to the composition root with its own job receipts. Preserve ordinary chat semantics. |
| config, openai_provider, Gateway, RateLimiter | Role-based fallback, context checks, explicit keyless loopback, direct loopback transport, bounded response body and per-attempt bookkeeping. Reuse the free gateway for planning and synthesis. One logical request can have several attempts. |
| Frozen ToolSpec, Tool, PermissionRequest and PermissionBroker | The broker evaluates declared touches/risk and the lower of instance/task modes. Unknown touches raise risk but Full Access can still flag and allow. Derive risk from resolved effects and deny unknown operational effects before calling the broker. |
| SpendGuard and UsageLedger | SpendGuard's in-memory check and record are separate. Generic Gateway checks zero estimated spend before a paid attempt and charges afterward. Quasar filters declared-paid providers before adapter construction. Historical usage cannot reserve money. |
| ConversationStore and EventLog | Conversation count/list validate the first event of every task as a conversation header. EventLog.append commits independently. Job streams in that table would break enumeration and separate commits could split approval from audit. |
| SqliteBrain, KnowledgeWeb and LearningEngine | Legacy unscoped memory can read all projects. M3 web lookups are exact-project, revisioned and bounded. Use exact web scope for new operational reads. Stored procedures and learning approvals convey no execution rights. |
| runtime_context, knowledge_context and KnowledgeSession | Budgeted references, secret screening, explicit model extraction and durable started receipts. Reuse context limits and known-key screening. Planning inputs also need explicit disclosure authorization. |
| cli, knowledge_cli and diagnostics | Existing local commands compose one runtime. New commands should call the same service as future clients. Generate scoped aggregate diagnostics and initialize operations storage lazily. |

See [broker rules](../specs/T08.md), [hard limits](../specs/T19.md), [spend](../specs/T09.md), [conversation persistence](../specs/T21.md), [runtime](../specs/T24.md) and [knowledge architecture](M3_ARCHITECTURE.md).

## Request through outcome

1. The local trusted entry point establishes principal, node, session, allowed projects and modes. The user supplies a request ID, objective and optional explicit operation. Restrict discovery before reading project resources.
2. Route explicit calculation and graph inspection deterministically. Free-form explanations use normal synthesis. Explicit requests to plan may use a free model for language interpretation. Ask for clarification on ambiguous consequential intent. Chat replies have no dispatch channel.
3. Give the planner a filtered catalog and authorized evidence. Deterministically validate its returned plan. A stored procedure is a proposed sequence subject to the same validation. Filter knowledge for outbound visibility and budget before supplying it to inference.
4. When dependencies complete, resolve typed inputs and resources. Classify actual effects, compute the action digest and present a human-readable preview. Required approvals come from policy. The model cannot supply them.
5. Persist acceptance and audit before returning an accepted receipt. Check authority and current bindings again when claiming an attempt. Commit dispatch intent before performing an external effect.
6. Verify against the registered postcondition and persist both effect and verification status. On explicit request submit a separate learning proposal citing the verified outcome. A failed knowledge delivery can retry by receipt independently of the action.

## Proposed contracts

| Function | Input → output | Bound or invariant |
| --- | --- | --- |
| classify | request + trusted session → compute, inspect, plan, synthesize, clarify, unsupported | Explicit operation selects deterministic behavior. Unknown names cannot fall back to a shell. One logical planning request per submission. |
| validate_plan | untrusted JSON + filtered registry → typed immutable DAG or reason code | Initial limits of 16 KiB, 16 steps, 32 dependency edges and depth 6. Reject duplicate keys/IDs, nonfinite numbers, cycles, unknown fields, unregistered versions, dynamic capability names and undeclared dependencies. |
| describe | principal/project + stable ID/version → descriptor or unavailable | Static internal registration. No plugin loading. Declare input/output types, resource class, permission floor, upper effects, deadlines, cancellation, idempotency, verifier and audited fields. Reject duplicate registrations. |
| resolve and classify_effects | typed step + validated predecessor outputs → canonical args, resource bindings, effects, preconditions, verifier | Inspection requires its own scoped right. No authority fields in payloads. Reject unsupported, stale, ambiguous or excessively large inputs. |
| authorize | bound action + current policy, principal and grants → deny, ask, allow, flag | Intersect all restrictions. Persist single-use approvals. A flag must be durable before dispatch. |
| dispatch and verify | claimed attempt + bound resource → typed result, effect disposition and evidence | Cap result at 16 KiB initially. Perform capability-specific readback. Distinguish exception, known no effect, known effect with failed verification and unknown effect. |
| service | propose, preview, approve, submit, inspect, cancel, reconcile → scoped receipts | Authenticate on every entry point. Index job and grant lookup and paginate audit. No DB transaction spans a human prompt or provider call. |

Example untrusted plan for an explicit evidence request:

```json
{"v":1,"objective":"Inspect the claim's recorded evidence","steps":[{"id":"s1","cap":"knowledge.evidence","version":1,"args":{"entity":"11111111111111111111111111111111"},"after":[]}]}
```

The service assigns plan ID/revision and step state. Add validated preconditions, expected effects, authorization requirements, verification predicate, progress and failure fields to its internal representation. A dependent input can reference a named scalar output field of a declared predecessor. Validate types both before planning acceptance and after materialization. Resolve and authorize the concrete step then. Preserve visibility across dependencies. Block descendants of a failed step. Report partial completion with committed effects. A result carries version, step ID, typed value, disposition and supporting (node, project, entity, revision) references. An empty edge list warrants “no recorded evidence in this scope.” Model synthesis can explain it but cannot certify a write.

## Initial catalog and resource binding

| Capability / v1 | Contract, limits and verifier |
| --- | --- |
| math.multiply | Two signed 32-bit integers, reject bool and coercions. Return their exact integer product. Pure, repeatable, bounded, no process or expression evaluator. Verify with arithmetic identities and vectors. |
| knowledge.evidence | Exact project and record ID, up to 20 edges. Read under one snapshot, return revisioned references. Check endpoint scope and caller's disclosure rights. Repeat reads can observe newer revisions. |
| scratch.create_note (conditional) | Create one private job-owned artifact in SQLite, limit 2 KiB. Generate ID internally. Unique job/step, exact owner/project, no automatic learning or outbound visibility. Verify owner, bytes and revision by readback before commit. |
| Other categories | Filesystem inspection requires verified platform binding. Filesystem writes, process operations and system changes stay unregistered. Diagnostics expose explicitly enumerated aggregate fields only. |

Start with a one-second compute and five-second local database deadline as design budgets subject to measurement. Interrupt reads cooperatively. An atomic artifact commit is noninterruptible. Log capability/version, scope, outcome, bounded reason and proof reference. Exclude raw content. Cap integer sizes and SQLite work independently of wall time.

A future file adapter takes a trusted project-root ID and relative components. Never expand environment variables, shell syntax, home or working directory. Refuse absolute, device, UNC and traversal paths, alternate streams, reserved names and ambiguous case/normalization aliases. Require a known owner, allowed type and scope. Reject links, reparse points, mount changes and hard-linked files with uncertain ownership. Resolve using no-follow traversal from a bound root and check parent/target identity. Execute using the checked handle, or an exclusive relative create under its bound parent. A final string-path recheck followed by reopening is insufficient. Disable an adapter on any platform lacking an adequate primitive. Resource inspection must avoid leaking existence outside scope.

## Authorization

Canonicalize a fixed versioned envelope using validated types, explicit nulls, UTF-8 and sorted JSON keys. Bind SHA-256 digest to node, principal/origin, project, job/step, plan revision, capability/version, parameters or content digest, resource identities and expected versions, effect/destination, quantity, postcondition and policy epoch. Show readable fields before consent. Hashes identify content; only a trusted approval issuer can grant authority.

Build ToolSpec from the registry floor plus actual resolved effects. Use min(instance mode, task mode), intersected with principal and resource rights. All broker hard limits deny even with consent: permissions, audit log, credentials, spend and public exposure. Trusted service writes of audit records are inaccessible to capability callers. ASK requires an unexpired matching grant. ALLOW_AND_FLAG requires durable audit. The initial consequential capability additionally requires affirmative approval even if the broker allows it. Proposal, inspection, execution, modification and repeat rights are distinct.

Store immutable grant ID, digest, issuer, grantee, session/policy epochs, UTC issue/expiry and max uses (initially one). Append consumption and revocation events. Serialize claim, current checks and single consumption. Changed inputs, resource state, policy, visibility, session, capability or effect invalidate the preview. Require a fresh resolution/approval. Invalidate timed grants on uncertain time/clock rollback. Revocation before claim wins; after dispatch record cancellation and inspect actual effects. Never promise retroactive revocation of a disclosure.
## Durable jobs and recovery

Place lazily migrated op_* tables in conversations.db using an operational connection, foreign keys, finite busy timeout and one transaction per transition. This groups user work with its originating interaction without changing ConversationStore or its header format. A job may exist without a conversation. Initial migration creates its schema marker, constraints, indexes and audit triggers in one transaction. Reject newer operation schemas, preserve old conversation reads, and test failure at each DDL boundary.

| Table | Key and role |
| --- | --- |
| op_request, op_step | Unique (node, principal, normalized project, request ID), immutable request digest, job ID, plan revision, typed inputs, dependencies, state/version. Use an explicit non-null global scope key. Index (principal, project, state, job). |
| op_grant, op_grant_event | Grant bound to step/action digest. Unique single consumption, immutable issue and revocation history. Index by grant ID and grantee. |
| op_attempt, op_audit | Unique (job, step, attempt number). Record claim owner, expected version, start, disposition, reason and proof reference. Append-only events with unique (job, sequence), in same transaction as state. |
| op_artifact | Immutable private content and digest, unique originating (job, step). Insert, verify and finish in one local transaction. |
| op_delivery | Unique verified outcome and learning purpose. Stage explicit delivery to brain.db, reconcile M3 acquisition receipts and record outcome separately. |

**Transitions.** Store a proposed draft. After validation it moves to awaiting_approval or queued on policy allowance. Required consent and acceptance commit together. A draft receipt acknowledges only the draft. On denial record failed/no_effect. A queued job is accepted only after identity, scope, plan, authorization and audit commit. Same request ID and digest returns its receipt; same key with different content returns conflict. Duplicate submissions across two connections must cause one insert.

Claim queued → running using a conditional version update when dependencies pass. Check grant, revocation and current resource binding in the same critical section. Stale bindings return to review with invalidated authorization. Journal a started attempt before external effects. Running → completed requires durable proof; → failed carries a definite disposition; → recovery_required when effects are uncertain. Preserve prior committed steps. An interrupted attempt with *proven* nonexecution may become interrupted. Explicit retry from interrupted allocates a new attempt and fresh authority. Reconciliation may mark completed with independent proof, failed with confirmed disposition, or keep recovery_required. No timeout alone proves nonexecution.

Start with an explicit foreground worker, one active worker per data directory. Require proven exclusive OS-lifetime ownership for startup recovery across processes. When ownership is ambiguous, allow inspection only. A vanished worker with an external dispatch marker produces recovery_required, even if a new worker holds its lock. For local SQLite artifacts, uniqueness and atomic completion allow readback to distinguish rollback from completion. A separate external effect cannot share that transaction. Compensation would be another authorized, verified action.

Awaiting/queued cancellation commits before a competing claim or returns the current running state. Running cancellation records a request; a cooperative adapter returns stopped-before-effect, pending, or too-late with evidence. A completed artifact stays completed. Record cleanup separately. Final status cannot be cancelled when work continued or committed. A failed pre-dispatch audit prevents execution. A failed post-effect commit requires reconciliation before another attempt. Do not retry a provider call to fix a missing receipt.

## Future financial transaction

Free-only remains the runtime default and the implementation scope. A future financial control must sit immediately before *every* gateway adapter attempt, including fallback, explicit extraction and any future probe. Bind owner consent to account/endpoint, provider, model, request digest, principal/project, currency, maximum total, permitted attempts and expiry. Use integer currency units with a conservative rounding rule, versioned prices, and a provable upper bound including input, output, fixed charges and fees. An estimated token count and a low predicted price do not establish that bound. Missing enforceable provider limits, accounting identity or pricing blocks dispatch.

Place reservation state in versioned tables in usage.db. In BEGIN IMMEDIATE compare settled cost plus all outstanding holds plus proposed worst-case cost against both budget and per-request ceiling. Reserve a unique attempt, check authorization again and mark dispatch intent before handing it to the adapter. A proven pre-dispatch rejection, expiry or revocation releases the reservation. After dispatch hold the maximum until authoritative billing reconciliation. Timeouts, missing or ambiguous usage, duplicate bills, rate changes or accounting errors must never free budget silently. Settle an authoritative bill once and release any excess hold. Record unexpected overage and freeze paid dispatch for operator review. Reject an unapproved paid fallback before adapter invocation. A permitted fallback requires its own reservation and sufficient remaining total authorization even if the previous attempt may have charged. Retain successful output independently of settlement. Test entirely with fake billing and counters. Enabling actual billing needs a separate owner decision.

## Clients and federated authority

The in-process service accepts a trusted PrincipalContext separately from a versioned request DTO. CLI, a future protected local API, Prism and phone clients call identical methods and policy. A transport authenticates its caller before constructing this context. No client body may claim Full Access, override node/project ownership or attest approval. Scope every status, audit, cancel and reconciliation operation. Check device/session revocation on reconnect. Durable request ID deduplicates work independently of transport retries.

Future remote access requires per-device protected credentials, authenticated encrypted private transport, nonce/replay checks, short-lived sessions, revocation and least-privilege operation scopes. Audit device and principal IDs without secrets. A private network alone cannot establish authority. Remote approval of local writes needs a separate policy. Federation needs a versioned description/proposal/receipt interface, verified peer identity and explicit delegation limited by audience/node, target, effects, expiry and use count. The destination applies its own policy and keeps its own audit. A Knowledge Web origin ID conveys provenance only. No coordinator, public listener, mobile client, peer discovery or synchronization is required for M4.
## Worked admission and failure example

For “save this two-line observation in project Atlas,” propose one scratch.create_note step. The resolver looks up Atlas through the authenticated local principal, checks the byte length and secret policy, and binds a create-only effect in that project's private operational store. The preview displays the exact content, destination, one-create limit, verifier and expiry through the private local approval UI. Never put this content in process arguments or routine logs. Approval covers that revision of that step only.

The service API proposed for this flow is:

```text
propose(principal, request_id, project, objective, explicit_mode) -> DraftReceipt
preview(principal, job_id, step_id, expected_plan_revision) -> ActionPreview
approve(approver_context, preview_id, expected_digest, expiry) -> GrantReceipt
submit(principal, job_id, step_id, expected_digest) -> AcceptanceReceipt
inspect(principal, job_id, after_event, page_limit) -> JobSnapshot
cancel(principal, job_id, expected_state_version) -> CancellationReceipt
reconcile(authorized_reviewer, attempt_id, proof_reference) -> ResolutionReceipt
```

The approval UI is a trusted path separate from planner messages and piped tool output. Use a cryptographically random challenge carried by the preview, consumed by the approving principal and bound to the action digest. A digest typed by the model or a grant receipt supplied by an untrusted client has no effect. Submission looks up the server-side grant. No remote endpoint is implied by these signatures.

Suppose approval commits and the worker then exits before creating the note. On recovery, acquire exclusive worker ownership and inspect both attempt and scoped artifact. If SQLite rolled back the write transaction, there is no artifact and the completed transition is also absent. Record proven nonexecution, preserve prior grant consumption and offer a fresh preview. If both artifact and completed transition exist, return the original receipt. An artifact with mismatching proof or missing expected state is an integrity incident; isolate it for review. For an external write the absence of a local receipt would leave the effect unknown.

Apply the state machine per step. Derive the parent job view from step dispositions in the same snapshot: completed when every required step is verified, recovery_required if any effect is uncertain, otherwise blocked/partial if a required step failed after earlier work succeeded. Preserve cancellation and partial-effect detail in the receipt. Run only dependency-ready steps in stable order. Start with one worker, at most one active attempt per step and zero automatic execution retries. Return a bounded page of at most 50 jobs or events per call. Persist structured results privately only as required for dependency resolution and proof. Screen data at each read/disclosure boundary, including reuse of stored outputs.

Restore is an administrative action outside the tool catalog. A restored snapshot may resurrect a valid-looking grant or hide a later consumption. Bring it up in inspection-only mode, revoke all snapshot grants and start a fresh authorization epoch before admitting work. Require reconciliation against independent evidence for outstanding external effects or financial holds. If an installation cannot distinguish an old image from authoritative current state, it cannot safely auto-resume consequential work.
