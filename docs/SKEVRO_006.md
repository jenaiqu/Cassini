# SKEVRO 0.0.6 workstation decision and integration

Baseline `4b34854` is the 0.0.5 handoff. Windows CI verified its unsigned installer and isolated in-place upgrade. The supplied workstation image gives priority to a broad work surface, quiet dividers, and a narrow contextual inspector. The 0.0.5 screenshot shows competing rows of navigation and conversation controls. Otty's terminal-first density, TermSplit's project-oriented navigation, and Linear's component consistency inform the layout. SKEVRO keeps its existing glyph artwork, terminology, and interaction design. [Otty](https://otty.run/) · [TermSplit](https://termsplit.com/) · [Linear design](https://linear.app/now/how-we-redesigned-the-linear-ui)

## Frontend decision

| Concern | Extend Tk | PySide6 / Qt |
| --- | --- | --- |
| Visuals and custom UI | Existing native widgets and Canvas can render the proposed rail, inspector, and restrained terminal surfaces | Styles, delegates, and custom painting offer finer fidelity and control |
| Text, motion and docking | Tagged text supports exact clipboard, bounded pages and code. Existing timers and native splits already integrate with Core | Rich text and syntax tools, property animations, and dock widgets reduce custom code for larger scopes |
| Windows accessibility and DPI | Current system DPI awareness and explicit keyboard controls. Mixed-monitor scaling and assistive technology require native acceptance | Qt offers a stronger platform abstraction for per-monitor DPI and accessibility. Actual behavior needs Windows testing |
| Event loop and Core | Keep the verified Tk timer, serial worker and in-process calls | Rebuild views, lifecycle and event bridging. Keep the same Core and data stores |
| Memory, startup and packaging | Known 0.0.5 baseline and existing Windows freezing path | Qt runtime, platform plugins and packaging increase the dependency footprint. Relative memory, startup and build size are unmeasured |
| Maintenance and rollback | Reversible desktop-only checkpoints. Previous installer and profile format remain compatible | A functional prototype and like-for-like Windows measurements are prerequisites for an owner decision |

Retain Tk for 0.0.6. The proposed shell and activity views fit the existing bounded controls. There is no Qt prototype or claim of measured parity. A migration stays outside this release. [Desktop authority decisions](M6_DECISIONS.md) · [Core authority boundary](M5_M6_BOUNDARY.md)

## Capability integration

| Workspace | Backend entry points | Authority and storage | Presentation, failures and cancellation | Verification |
| --- | --- | --- | --- | --- |
| Core | Quasar conversation/history/submit; Model Manager; scoped Knowledge query | Existing context filtering, free routing, ledger and persistent conversations | Paged transcript, explicit copy, protected optional draft, managed Ollama streaming/Stop. Failed and partial output have distinct handling | Desktop transcript, cancellation and loopback inference fixtures |
| Operations | Operations receipts/records/submit/stop; Background status | Owner and project scope; existing checked grants, audit and attempt data | Queue/cancel via explicit confirmation, audit cursor, state/timestamps; recovery and owner grant issuance stay with established CLI paths | Scope, lifecycle, recovery and audit fixture tests |
| Knowledge | KnowledgeQuery and revision provenance/relationships | Existing project scope and disclosure filtering; reads only | Search/filter, record and source inspection, stored relationships. Knowledge writes and learning review remain in the CLI | Scoped real SQLite fixtures |
| Projects | Missions, mission_records, project decisions, local research, scoped jobs and knowledge | Owner/node/project checks. Existing objective, checkpoint, decision and research stores | Read-only project and objective history. Mission and grant mutations stay in the CLI | Mission, checkpoint and scoped project fixtures |
| Systems | Model Manager, Core diagnostics, platform telemetry, signed release update handoff | Local model configuration, owner-approved installation, verified GitHub release package | Runtime discovery/setup/test, real resources or unavailable, failed update feedback. Live signed production update requires an owner certificate and actual release | Platform, model, packaging and update fixtures |

The desktop does not become a new execution authority. This matrix covers workstation exposure. M4–M6 capability and approval definitions remain in the canonical milestone docs.

## Workstation delivery

- A compact header and left rail free the center for conversation and technical work. The right inspector shows model, session, last request, and actual context counts. The console can dock, expand, and collapse. The command palette carries the layout presets. Core keeps proportional prose and monospace code.
- History searches the most recent 100 conversation headers by ID or project. In a conversation, **Find** searches displayed text and **More turns** widens the history window to 100 recent turns. Complete-message and code-block copy still work. The page budget can move old messages out of the display while the source conversation remains stored. Full Markdown and LaTeX typesetting are outside this pass.
- Operations places the queue beside Overview, Attempts and Audit inspectors. A blank project opens the default scope. Knowledge shows the actual record as well as provenance and relationships. Projects lists scoped jobs and knowledge beside mission and decision inspection. Systems can sample reported local CPU, free memory, and storage on demand.
- The Activity console provides live, historical, diagnostic, command and reference views with source and severity filters, detail inspection, pause and resume, filtered text export, and bounded storage. Only the displayed console text is exported. Job state comes from actual records. Mission-linked checkpoints remain in Projects.
- The approved 88 × 44 archer plays alongside initialization. 0.0.6 opens the workspace when required Core checks finish. **Systems → Preferences → Play the full archer intro at launch** restores the explicit visual wait from 0.0.5. Reduced motion selects the final pose. Startup errors remain inspectable. The installed and offline replay use the original artwork and frames.
- The existing signed updater and release channel remain in use. Production signed update acceptance still requires a real signed release. [Update procedure](SKEVRO_UPDATES.md)

## Same-machine measurements

Python 3.12.14 and SQLite 3.53.1 under a disposable Linux X11 display. The same `python -m tools.skevro_bench` harness ran with both revisions. The large transcript has 40 turns, 150,801 displayed characters and one 91,000-character code block. Fresh starts spawn Python and create a new profile on a warm OS. Repeat starts reuse the profile in fresh processes.

| Measurement | 0.0.5 | 0.0.6 |
| --- | ---: | ---: |
| Fresh profile, process to workspace | 2,236 ms | 392 ms |
| Median across five restarts | 2,058 ms | 345 ms |
| 40-turn restoration render, median | 27.89 ms | 6.07 ms |
| History query, median | 6.81 ms | 6.83 ms |
| 500-event delivery | 9.88 ms | 10.49 ms |
| 2,000-event delivery | 8.64 ms | 9.18 ms |
| Twelve workspace switches | 23.55 ms | 24.25 ms |
| Twenty console open/close cycles | 171.68 ms | 196.58 ms |
| Idle process CPU over two seconds | 15.55 ms | 19.32 ms |
| Idle / after rendering RSS | 46,828 / 49,172 KiB | 45,044 / 47,152 KiB |

The largest contributors to the change are the removal of the default animation wait and rendering a restored transcript in one update, with a single scroll-to-end. Console filtering adds some processing. A separate managed Ollama-shaped local HTTP fixture took 58.73 / 57.34 ms to first visible text, 40.42 / 38.27 ms to complete required Core initialization, and 37.92 / 48.98 ms for the readiness probe. Those are single synthetic samples. They do not measure live Ollama inference, hardware utilization during inference, long-session memory, mixed-monitor DPI, or native Windows startup.

## Owner acceptance

1. Close SKEVRO and use the versioned Windows test installer over 0.0.5 in the same location. Open the old profile, check conversations and layout, then restart.
2. Check the Core and Operations layouts at standard and enlarged Windows scaling, with the console docked below and beside the workspace. Check keyboard navigation and event auto-follow, pause, search and export.
3. Test an installed Ollama model with a long coding reply, then cancel a second response. Reopen the conversation and check that the first answer persists and the second has no partial reply.
4. Use an isolated profile for provider disconnect, blocked or recoverable operations, startup Retry, and the optional full intro with reduced motion.
5. Publish a signed test release only after configuring the owner signing identity. Use a disposable profile to verify download, verification, restart and recovery. [Signed update and rollback instructions](SKEVRO_UPDATES.md)
