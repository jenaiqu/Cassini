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
