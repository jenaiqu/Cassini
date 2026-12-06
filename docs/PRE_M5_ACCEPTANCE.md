# Pre-M5 acceptance

The accepted M4 baseline was `c4219f0` on local main. The Linux acceptance run returned **704 passed in 24.02s**. Ruff, both size checks, Python compilation and six synthetic model-evaluation cases passed. The frozen contracts, architect-owned permission and spend modules, existing tests and specs match the starting checkout. Use [the hardening report](PRE_M5_HARDENING.md) for design dispositions and [the performance report](PRE_M5_PERFORMANCE.md) for reproducible measurements.

| Gate | Evidence |
| --- | --- |
| Authorization and private writes | M4 tests run the real terminal consent prompt and reject piped, missing, expired, substituted, replayed and out-of-scope approval. The new preview expiry and sidecar verification extend this gate. |
| Audit and concurrency | Existing tests race approvals/jobs and block a direct unauthorized insert. Completion and audit fault injection verify transactional rollback. The plan-link regression rejects an ignored write and checks both job and audit stay absent. |
| Recovery and SQLite | Child exits after claim, inside the write transaction and after completion were exercised by the full suite. Schema migration failure, unknown versions, independent connections, a bounded busy error and read-only opening during another writer are covered. |
| Isolated backup and restore | Quiesced and backed up all three synthetic stores with SQLite's backup API. A reopened copy preserved both node IDs, a scoped pinned note, a revised claim, a pending proposal, a verified job, its audit and usage totals. A synthetic turn continued the same conversation after reopening. Each copy passed integrity_check and foreign_key_check. Existing tests check scratch grant invalidation on a new file identity. |
| Planning and outbound disclosure | A cancelled planning receipt remains cancelled after a late result and stages no job. Existing regressions cover scripted-instruction data, rotated synthetic credentials, project scope and paid routing exclusion. |
| Retrieval | Compared ranked results to the baseline SQL, including exact project, private visibility, lifecycle and deterministic tie breaking. Conversation listing keeps validated creation order and issues one SELECT. |
| Live runtime | Existing provider adapter tests, counted fake planning and six fake local-model cases passed. External inference and target hardware were outside the measured environment. |

## Windows workstation acceptance

Run the existing [Windows verification and restore procedure](PRE_M4_ACCEPTANCE_PLAN.md) on the intended Windows 11 account with a second ordinary test account and fresh synthetic stores. Run `Get-Acl -LiteralPath $path` and `icacls $path` on the root, database files, backups and each live sidecar. Check inherited rights and attempt reads and writes from the unauthorized account. Observe transient SQLite files while a fixture writer is active. Verify that the authorized account can maintain a private data directory without broad ACL changes. Then quiesce all writers, back up all stores to a newly protected location, restore under a second isolated root, run both SQLite integrity checks and exercise the runtime and receipt comparisons above. Check restored job and grant consistency. Keep Windows scratch execution disabled until an actual Windows identity, ACL and terminal boundary is implemented and verified. Basic Python portability and POSIX protections do not establish these properties.

## Primary local model of at least 6B parameters

On the actual target workstation, record Windows build, CPU, RAM, dedicated VRAM, driver, backend build and ambient load. Select an already approved general-purpose quantized model whose documented parameter count meets **6 billion or more**. Record exact artifact hash, quantization, mapped memory and layer offload. Keep the backend on explicit keyless loopback. Configure the served ID under both chat and extract for the existing harness. Include a separately configured free plan role when evaluating draft generation. Run the default synthetic evaluation first and then use the documented local-config procedure only on the authorized workstation. [Model configuration](M3_LOCAL_MODEL.md)

Run held-constant arithmetic, scoped knowledge/evidence, conflict, malformed JSON and typed planning prompts. The explicit arithmetic route must dispatch zero calls. Plan outputs must pass the same schema validator and remain drafts. Record model load time, first-token time using backend or streaming instrumentation, generation throughput, complete latency, GPU and RAM usage, usable context and output validity across repeated runs. Try the 4,096-token test point at documented offload settings and size up/down within the selected model's supported context. Separate provider time from runtime overhead. No model files or supported physical GPU were used for acceptance in this Linux session.

## Release decision

The local Linux implementation has passing security, data integrity and regression gates. Windows scratch enablement and 6B live-model verification remain gated on the actual target machine. M5 starts from this verified checkpoint after a separate implementation assignment.
