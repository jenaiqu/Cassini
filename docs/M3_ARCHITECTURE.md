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
