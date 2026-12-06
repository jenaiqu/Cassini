# Decision record · The Knowledge Web in the brain database

## Ownership and compatibility

The M2 checkout at `5d09aed` has one owner for each data domain. ConversationStore writes versioned events to conversations.db, the Gateway appends content-free accounting to usage.db, and SqliteBrain maintains explicit notes and FTS in brain.db. Existing tests require the brain's SQLite user_version to equal 1. M3 adds its own transactional schema marker, tables and FTS index to that same connection. Explicit notes retain their stable IDs, CRUD API and project semantics. A note becomes structured knowledge only through an explicit acquisition operation.

The dependency order is storage and migration, then scoped entities and graph integrity, then controlled acquisition, retrieval, runtime/CLI and local evaluation. Only the runtime's existing Gateway may contact a provider. Knowledge reads, writes, extraction of structured input, approvals and graph queries are local deterministic operations.

## Boundaries and invariants

An entity has a random, stable ID, a logical origin node, a kind, one project and a fixed visibility. A missing project denotes only the global namespace in the web. Every relationship and provenance reference stays within the same namespace. The legacy memory API retains its own global/unfiltered contract. The default visibility is private to local inspection. Reference and shareable records are eligible for synthesis; export additionally requires explicit selection of shareable records. The owner controls these settings at creation. Contents never determine privileges.

An entity has one current revision. Revision numbers increase under optimistic concurrency checks. Append-only revision snapshots capture the text, structured fields, timestamp, reason and source revision. Independent validation records describe what the operator checked, against which version of evidence. A dispute is independent of evidentiary standing. Superseded and retracted records remain historically inspectable. A source records an explicitly supplied origin or an unknown origin. A source's existence alone cannot validate a claim.

A single write operation uses a local SQLite transaction. Each graph edge records both endpoint revisions. Historical evidence remains addressable after a correction. Incoming and outgoing indexes support bounded traversal. The node ID belongs to the data directory and identifies a logical installation. Restoring that directory restores the same node. A new independent installation starts with a new data directory.

## Recovery

Close all writers before copying the directory, or use SQLite's backup API for a consistent brain snapshot. Preserve conversations, usage, brain and configuration under the same private backup policy. Verify restore on a separate directory by opening legacy memory, checking graph history and provenance, and running SQLite integrity and foreign-key checks. The web migration rolls back as a unit on failure and rejects newer schema versions. Restoring the verified snapshot is a rollback option. Shell copying of a live WAL database's main file alone can omit committed records.

## Public interfaces and persistence

`Quasar.knowledge` exposes a `KnowledgeWeb` with a store, search, traversal, validation, history and reasoning. `Quasar.learning` handles proposals. Entity, Edge, KnowledgeQuery, Proposal and ExtractionResult are Python records. Exchange JSON and structured extraction each carry an explicit format version. SQLite table names and views are implementation details.

| Storage | Records and rules |
| --- | --- |
| `kw_entity`, `kw_revision`, `kw_fts` | Immutable identity and scope, a current revision pointer, a unique creation receipt, immutable snapshots and an index of current text. A retry of the original creation returns the existing identity with its current revision. |
| `kw_edge`, `kw_resolution`, `kw_validation` | Endpoint revisions, declared or candidate state, operator reasons and evidence revisions. A changed assertion, evidence record or underlying evidence source ceases to carry its earlier validation. |
| Learning policy, proposals and extraction receipts | Exact project, versioned input references, pending/rejected/accepted decisions and job outcomes. The receipt for a model call is committed before dispatch. |

The brain retains SQLite user version 1. The web initializes lazily in one write transaction. Web schema 2 also upgrades a version-1 web by rebuilding the current-status view in that transaction. The separate learning schema starts at 1. Foreign keys and unique constraints back the Python invariants. Writers use SQLite's write lock and expected revision checks. A failed nested write rolls back to its savepoint. Concurrent local connections can retry transient busy errors. Distributed writes and cross-database atomic commits have no guarantee.

## Record and graph semantics

The eight kinds are source, claim, evidence, concept, hypothesis, question, decision and procedure. Structured propositions require a subject, predicate and value together. Source type defaults to unknown. Optional source fields include reference, excerpt, method and fingerprint. Provenance inspection resolves the recorded source revision. A procedure includes its objective, prerequisites, inputs, steps, outputs, constraints and limitations.

| Relationship | Interpretation |
| --- | --- |
| `supports`, `validated_by` | Evidence supports an assertion. A successful validation also links the assertion back to that evidence. Only the validation operation can create the latter link. |
| `contradicts`, `related_to` | Symmetric. One row records either direction and may be marked candidate. Resolving a contradiction preserves its declaration, original reason and resolution. |
| `derived_from`, `depends_on`, `applies_to` | The source derives from, requires or applies to the target. Dependency cycles are rejected. General relatedness can be cyclic. |
| `supersedes` | The source is the declared successor to another record of the same kind. An explicit consolidation atomically retires the older identity and records the edge. |

Reads match both endpoint revisions. Use `edge-history` to inspect an older declaration and its resolution. Validation history survives corrections. Current standing and dispute state are separate, so a supported assertion can have competing evidence. A reasoned retraction or supersession appends a revision and removes the record from default current searches. The stored snapshots survive.

## Retrieval and runtime

Direct ID lookup and scoped FTS5 search have deterministic tie-breaking. Search supports kind, epistemic status and lifecycle filters, up to 16 query terms and 50 results. Walks inspect incoming or outgoing indexed rows, deduplicate edges and visited nodes, and allow up to four hops and 64 returned edges. A SQLite progress handler also interrupts excessive work, including scans through stale or private neighbors. Dependency insertion checks up to 256 encountered edges before conservatively refusing an unproven link. Deterministic reasoning reports recorded evidence, conflicts, dependencies or gaps with IDs for inspection. Its conclusions apply to the selected scope and bounds.

For synthesis, M2 first builds its existing memory references. M3 uses available space after allowing for recent dialogue. The runtime caps the combined reference budget at 1,000 characters. It takes up to six current, reference-eligible FTS hits in the exact project, prioritizes supported or stronger hits within that set, and includes complete lines that fit. A line can carry a source revision, a short excerpt from one linked evidence record, a visible conflict qualification and procedure preconditions. Context assembly checks the estimated request budget again. The `knowledge context` command explains a standalone web selection by ID and budget omissions. The final runtime allocation also depends on legacy notes, provider context limits and dialogue.

Reads and administrative commands use zero model calls. A normal turn goes through the existing gateway only after reference assembly. Optional web-read failure increments a runtime counter and permits an ordinary response using eligible legacy context. A failed knowledge write or extraction returns an error. The existing provider-attempt ledger remains responsible for actual dispatch accounting. The one-call measurements used one healthy synthetic target.

## Federation boundary

A version-1 exchange selects 1–32 shareable identities from one project, with at most 64 current edges and 256 KiB of JSON. Both endpoints must be selected. A source pointer is included only when its exact current snapshot was also selected. Validation checks shape, origin, uniqueness, revision references, relationship direction and cycles in acyclic relations. Status is labeled as reported by the originating node. A local checker can validate the document without importing state. The random node ID identifies an installation and provides no authentication or signature.
