# M6 architecture decision register

These records follow the repository's architecture decision-register convention. Owner policy remains binding. Engineering recommendations govern the proposed implementation after it is commissioned.

| Decision and authority | Context and alternatives | Rationale, risk and consequences | Modules and status |
| --- | --- | --- | --- |
| Owner policy · Keep M5 grant rules | Persistent scheduling could outlive approval. Automatic renewal would broaden authority. | Reread grants at every consequential boundary. Queued work may stop after expiry. Preserve completed receipts. | mission_store, operations, op_execution. Confirmed. Extends M5 without superseding its grant policy. |
| Engineering · One fenced scheduler in conversations.db | An in-memory queue loses claims. An independent persistence store complicates linkage and restore. | One short transaction binds schedule lineage and M4 admission. Write contention and drift need testing. | op_store, mission_work, future coordinator. Recommended. |
| Engineering · One shared inference slot initially | Multiple slots may improve throughput but risk interactive latency and VRAM failure. | Preserve foreground priority and establish measured limits before tuning. An uninterruptible running call can delay admission. | runtime, gateway, future resource controller. Recommended. |
| Engineering · Diagnose first and retain provenance | Live rewriting can erase contrary evidence. Read-only scans with linked findings preserve replayability. | Reuse M3 learning for reviewed repairs. Findings require cursor, retention and deduplication policy. | knowledge_query, knowledge_graph, learning, future maintenance. Recommended. |
| Engineering · Failures use observed disposition | Blind retry is easy but unsafe across interruptions. Operator-only recovery can stall routine work. | Permit bounded repair when no effect is proved. A possible effect goes to reconciliation. | mission_followup, operations, future recovery. Recommended. |
| M6-01 · Owner confirmed opt-in automatic startup | An explicit worker session gives clear consent. OS-level startup is more convenient but may continue work after reboot. | Implement the explicit session first. Require explicit owner opt-in and separate owner action for host startup registration. Keep Windows ACL, restore and cancellation as release gates. | background, background_cli, background_store. Local opt-in and launcher entry verified. Native registration pending. |
| M6-02 · Owner confirmed staged experimental controls | In-process fixtures work within the current registry. Isolated software experiments would need a new capability and explicit authority. | Implement specifications and controlled verification for existing capabilities. Run malformed input, authority, isolation policy, cancellation, audit and replay tests. Stage 3 needs separate approval. | experiment and M4 receipts. Stage 1 and bounded Stage 2 implemented. See the isolation review below. |

The first implementation can proceed under existing local authority once commissioned. Required platform evidence and owner deployment decisions gate rollout, while current model, client and deployment requirements remain in [M6/M7 boundary](M6_IMPLEMENTATION_PLAN.md#m6m7-boundary).


## Milestone authority matrix

| Area | Authorized implementation | Authorized runtime operation | Separate approval or deferred |
| --- | --- | --- | --- |
| M6-01 startup | Durable local policy, worker entry, lifecycle and recovery | Manual start, and automatic entry after explicit terminal opt-in | Owner initiates any OS registration. Native Windows registration and workstation acceptance remain open. |
| Background work | Fenced coordination over existing M4 and M5 services | Current exact resource, mission, grant and action permissions only | A startup setting confers no execution authority. |
| M6-02 experiments | Stage 1 specifications and Stage 2 controlled validation | Existing approved deterministic capability and verified receipt evaluation | Stage 3 new-code execution and artifact deployment require separate authorization and demonstrated isolation. |

[Experiment threat model and alternatives](M6_EXPERIMENT_ISOLATION.md) · [Implementation acceptance](M6_ACCEPTANCE.md)

## Completion decisions

- M6-01 now has a reviewed per-user Linux desktop adapter. Isolated registration, removal and conflict handling passed. Windows integration remains pending.
- Shared POSIX kernel locks reserve each active slice against interactive chat and extraction in the same data directory. This complements existing durable worker fencing. Provider calls from other runtimes or directories share no reservation.
- Recurring maintenance uses the existing coordinator and exact granted evidence IDs. Foreground or scheduled reads remain distinct from any knowledge correction.
- M6-02 retains typed arithmetic receipt verification. Stage 3 remains under the separate approval and isolation decision.

## Final integration evidence

- Research discovery reuses M5 exact-scope selection, and research reports reuse M4 verification receipts. Neither confers additional authority.
- Recurring diagnostics use the existing scheduler and persistent retry policy. The findings remain reviewable and read-only with respect to Knowledge Web records.
- Windows adapter tests can use a disposable registry key outside startup. Effective access acceptance requires a second account and native observation. The startup and worker authority matrix remains unchanged.

## SKEVRO desktop integration

The owner commissioned SKEVRO as a desktop interface to the existing Quasar Core. The native Tk shell makes typed in-process calls, serializes desktop service calls and uses the same local profile as the permanent CLI. This avoids a desktop network listener or a second execution authority. The Windows installer recipe packages the Core and Tk runtime. No platform rollout or native Windows acceptance is inferred from the Linux run. Approval issuance, startup and Stage 3 authority remain governed by the existing matrix. [Desktop build and acceptance](SKEVRO_DESKTOP.md)

### SKEVRO hardening

Desktop shutdown now retains the committed conversation reference before releasing its own profile lock. The desktop continues to serialize its Core calls and leaves CLI and background-worker ownership with the existing SQLite and M6 safeguards. Console live polling reads scoped, forward-only audit pages and formats only selected metadata. Atomic layout writes remain presentation-only. [Sprint behavior and evidence](SKEVRO_DESKTOP.md#hardening-sprint)


### SKEVRO startup and workstation

Desktop startup checks reuse Quasar's local store and Model Manager configuration. A bounded, read-only loopback check reports discovery, availability and residency independently of explicit inference testing. Workspace opening depends on the Core and storage, while provider failures keep offline workspaces usable. The workspace waits for the normal splash sequence and the required Core checks. The checks run concurrently, and the saved reduced-motion setting bypasses the animation wait. The owner-approved ASCII archer is packaged with the desktop. The startup and offline replay share a fixed-width glyph grid and animation timing. The Windows icon uses the same silhouette. [Desktop startup behavior and branding preview](SKEVRO_DESKTOP.md#workstation-and-startup-candidate)


### Desktop delivery and live responses

Desktop workspaces use the existing scoped operations service for explicit queue and cancel requests. The keyless managed Ollama desktop adapter can stream final-answer text through the original in-process Core routing and persistence. Partial output stays in the view and does not enter the conversation store. Authentication, paid-provider restrictions and operation approval continue to belong to the Core. Desktop releases reuse the per-user installer and profile. Update discovery occurs on explicit request and installation requires the official release digest, Windows signature and owner confirmation. [Desktop features](SKEVRO_DESKTOP.md#workstation-completion-in-005) · [Update channel](SKEVRO_UPDATES.md)


### Workstation reconstruction in 0.0.6

Retain Tk on the existing local Core boundary. Project and knowledge inspection use the existing scopes, and the console reports buffered records from the same audit store. Default startup reveals the workspace when required initialization is complete. The owner can still opt into the complete archer sequence at launch. The measured comparison and migration decision live in the workstation record. [0.0.6 workstation decision](SKEVRO_006.md)
