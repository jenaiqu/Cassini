# Quasar corrective and optimization plan

Security, authorization, privacy, data integrity, correctness and required functionality are release gates. Compare refinements on the same synthetic workload after those gates pass. The proposed 25% reasoning correctness, 25% reliability, 20% complex-task capability, 15% knowledge retention, 10% efficiency and 5% latency weights can guide future evaluations. This review did not measure model reasoning, task quality or learning.

## P0 · Correct before wider use

### QAR-01 · A configured credential can reach another provider through stored context

- **Classification and scope** — SIMPLIFY. `cassini/runtime.py` (`Quasar._routing`, `_validate`, `_infer`, `_redact`), `cassini/runtime_context.py` (`prepare`), `cassini/brain_rules.py` (`refuse_secrets`).
- **Current behavior and evidence** — The current input is screened against accepted configured keys. History and saved reference notes are assembled later, then sent to Gateway without the same check. Pattern filtering can accept opaque values, including a value stored before it becomes a configured credential. Two offline runs showed exact matches in the messages captured by a fake provider that did not own the configured value, once from saved notes and once from a completed turn after reopen. No real key or network was used.
- **Change and benefit** — Enforce known configured-credential exclusion across all assembled outbound messages before provider dispatch. Drop or redact contaminated optional context and fail closed when a mandatory message cannot be sent safely. Keep diagnostic strings free of values. Preserve unrelated persisted records. This puts current and recalled content under the same outbound rule.
- **Complexity, risk and dependency** — Small to medium. Substring handling can remove legitimate text, and too-early redaction can break paired history or context statistics. Specify the handling of matched content and accepted credential inputs before implementing. The owner should approve the blocking/redaction behavior. The architect must approve any frozen contract change, which is avoidable.
- **Acceptance** — Distinct fake providers, with previous dialogue, saved memory, rotated credentials, a mandatory match that causes zero adapter calls, and unchanged clean scoped context. Verify no leak through errors, diagnostics, replies or outcome persistence. Verify history remains readable locally.

### QAR-02 · Loopback endpoint selection does not enforce a loopback transport

- **Classification and scope** — SIMPLIFY. `cassini/config.py` (`_loopback`, `_provider_endpoint`), `cassini/openai_provider.py` (`urllib_transport`, `urllib_transport_with_headers`).
- **Current behavior and evidence** — Config recognizes loopback addresses and permits explicit keyless local HTTP. Both default transports call `build_opener(_NoRedirect())` without an explicit proxy policy. In an isolated synthetic environment, inspecting that opener confirmed it installed a ProxyHandler with an ambient HTTP proxy. When bypass rules do not cover the destination, ordinary urllib routing can direct the loopback URL via the configured proxy, which could receive request text and context. The probe inspected the opener and sent nothing.
- **Change and benefit** — Bypass ambient proxies for loopback destinations in the built-in transports. Preserve intentional HTTPS cloud proxy behavior and redirect refusal. Share the policy across both compatibility shapes. This keeps local endpoint routing local even if proxy environment defaults are permissive.
- **Complexity, risk and dependency** — Small. Some users may intentionally proxy local URLs. Cover current numeric and named loopback cases on supported systems. Owner approval is needed for the routing policy. No frozen contract change is needed.
- **Acceptance** — Two controlled loopback fixtures or transport mocks, with and without bypass settings. Verify the local request reaches the intended endpoint and the proxy sees zero local requests. Cover IPv4, IPv6 where supported, localhost, cloud policy and blocked redirects.

### QAR-03 · Smoke diagnostic can call a declared-paid target

- **Classification and scope** — SIMPLIFY. `tools/smoke.py` (`main`, `smoke_target`), `cassini/runtime.py` (`Quasar._routing`).
- **Current behavior and evidence** — Quasar omits paid adapters. The separate smoke entry point iterates role targets, looks up credentials and directly calls the adapter with no paid check or SpendGuard. A synthetic configuration produced one mocked adapter construction and one mocked probe for a target explicitly marked paid. No request was transmitted and no charge occurred. This is separate from the documented lack of paid authorization inside normal M2 use.
- **Change and benefit** — Skip declared-paid targets before key resolution or adapter construction. Report the skip without credentials. Keep free smoke diagnostics and the configured timeout. This applies the free-only guarantee to the diagnostic entry point.
- **Complexity, risk and dependency** — Small. Paid-only smoke runs will no longer probe providers. The invocation's skip status and exit code need owner acceptance. No architecture or contract change is required to enforce the existing rule.
- **Acceptance** — Paid-only and mixed roles, zero key lookups/calls for paid targets, deduplicated free targets, timeout and keyless compatibility, useful exit codes, and no change to runtime paid exclusion.

### QAR-04 · Default creation can leave persistent data readable by other local accounts

- **Classification and scope** — OPTIMIZE. `cassini/runtime.py` (`Quasar.__init__`), `cassini/eventlog.py` (`EventLog.__init__`), `cassini/brain.py` (`SqliteBrain.__init__`), `cassini/ledger.py` (`UsageLedger.__init__`).
- **Current behavior and evidence** — Runtime relies on mkdir defaults and SQLite creation behavior. With Unix umask 022, a synthetic run measured mode 0755 on a new data directory and 0644 on each main DB. Another local account could read these files if ancestors and ACLs permit traversal. A private ancestor can prevent access. No permissions were changed on an existing data path and no second-account read was attempted.
- **Change and benefit** — Give new runtime-managed paths private creation defaults and check existing path protection with platform-appropriate behavior. Account for journals, WAL, shared-memory files and temporary backups. Keep recovery possible for existing stores and avoid silently changing owner-provided shared paths.
- **Complexity, risk and dependency** — Medium. Windows ACL inheritance, explicitly shared paths and creation races need deliberate handling. Owner/architect approval is required for shared-path, repair and fail/alert policy. Any remediation of existing paths should follow a backup and restore check.
- **Acceptance** — Fresh creation under a permissive Unix umask with a traversable parent, SQLite sidecars, existing private and shared paths, preserved conversation/brain/usage reopen, and verified Windows ACL behavior on Windows. Test expected behavior for platform-specific unsupported or uninspectable permissions.

## P1 · Bound provider response resources

### QAR-05 · HTTP responses are read in full before validation

- **Classification and scope** — OPTIMIZE. `cassini/openai_provider.py` (`urllib_transport`, `urllib_transport_with_headers`, `OpenAICompatProvider._error_message`, `_parse_response`).
- **Current behavior and evidence** — Both success and error handlers call unbounded `read()`. Error formatting truncates only after decoding and redaction. The application can buffer an arbitrary response before it produces a diagnostic. A socket timeout is separate from an application byte bound. This is a code-path finding. No oversized or slow response was sent during the review.
- **Change and benefit** — Add an explicit response byte bound to production reads for successes and errors. Define an oversized response classification that preserves appropriate fallback and ledger behavior. Bound JSON parsing input and close the response on rejection. This limits memory use for a malformed or unexpectedly large response.
- **Complexity, risk and dependency** — Small to medium. Too small a cap breaks long completions or custom endpoints. Coordinate changes to these two transport paths with QAR-02. Approve limits and fallback semantics with the architect before implementation.
- **Acceptance** — Controlled short success and error, chunked/unknown-length near and over the bound, large malformed JSON, sanitized errors, compatible injected transport shapes, fallback and connection closure. Avoid assertions that depend on live service behavior.

## P2 · Optimize demonstrated scaling costs

### QAR-06 · Status performs one header query per conversation

- **Classification and scope** — OPTIMIZE. `cassini/runtime.py` (`Quasar.status`), `cassini/conversations.py` (`ConversationStore.conversations`), `cassini/eventlog.py` (`EventLog.tasks`, `first`).
- **Current behavior and evidence** — Status materializes the whole conversation list to count it. With 1,000 three-event conversations, tracing found 1,001 conversation SELECTs and a 10.87 ms median status call. Grouped enumeration scans the event index and sorts by minimum ID.
- **Change and benefit** — Provide a dedicated count path with a bounded number of SQL statements. Read header rows directly if validation is required. Avoid full Turn or Conversation construction when only a count is returned. Keep the listing path and its order.
- **Complexity, risk and dependency** — Small. Pure SQL counting can hide malformed/unsupported headers that currently raise. Architect approval is only needed if status is intended to change behavior on invalid records. No migration should be required.
- **Acceptance** — Empty, populated and reopened DBs, unsupported versions and malformed rows under the agreed behavior, unchanged list/history ordering, and a status query budget independent of the count of conversations.

### QAR-07 · Pin rendering fetches and constructs more records than it emits

- **Classification and scope** — OPTIMIZE. `cassini/brain.py` (`SqliteBrain.context_block`, `_scope`, `_row`, `_line`).
- **Current behavior and evidence** — The pin query scans and sorts. It materializes all matching pins, then formats each candidate despite a small character budget. At 10k notes with 1,251 pins, rare recall was 0.0745 ms median versus 5.957 ms with reference rendering. Broad FTS ranking contributed an independent 8.8235 ms median with no rendering.
- **Change and benefit** — Start with streamed ordered rows, running character counts and a safe stop once no remaining line can fit. Preserve scanning past a long line that does not fit if a shorter one can still fit. Compare an ordered partial index only if the scan/sort remains material after profiling. Keep BM25 baseline and measure common-term cases separately.
- **Complexity, risk and dependency** — Medium. Preserve pinned priority, chronology/tie-break, scope, whitespace normalization, overflow and deduplication. A schema index change requires architect approval and a backup/restore migration test. Optimize rendering without schema changes first if it improves the workload.
- **Acceptance** — Empty sets, mixed line lengths, budget boundaries, pinned plus FTS deduplication, cross-project exclusion, oldest/newest ties, and 100/1k/10k rare/common/scoped results against baseline contents. Record new medians, tail and stored size before claiming gains.

## P3 and deferred work

### QAR-08 · Resume repeats conversation-header reads

- **Classification and scope** — SIMPLIFY. `cassini/runtime.py` (`Quasar._start`), `cassini/conversations.py` (`get`, `history`, `start`).
- **Current behavior and evidence** — Four conversation SELECTs per traced warm submit include three indexed header reads and one bounded tail. Two header reads repeat validation already performed by the runtime path.
- **Change and benefit** — If doing adjacent conversation work, use the already validated header for the internal orchestration path. Preserve public validation. This would remove two indexed lookups and JSON decodes per resumed turn. The observed history time is small.
- **Complexity, risk and dependency** — Small if adjacent to QAR-06. Adding public bypass flags or broad abstractions would increase risk. Defer if a simple internal path cannot preserve validation. No approval beyond the relevant task is needed for behavior-preserving code.
- **Acceptance** — Unknown conversation, conflicting project, unsupported header, restart, interruption and assertion on internal query count. Keep standalone store entry points validated.

Startup simplification is **DEFER**. Help imports the runtime/adapter tree. Status opens all three stores, including a ledger it does not query, while some memory/conversation admin commands use only one store. This is bounded local cost and the import evidence is one sample. Before choosing lazy imports or lazy opens, define which commands may create a path and what should happen if a currently opened unrelated DB is unavailable. Also defer common-term FTS changes, ledger indexes, rolling limiter refinements, context estimate changes and JSON snapshot cleanup until a representative workload justifies them. The review proposes no consolidation or removal of capability.

## Implementation and owner decisions

1. Approve separate P0 corrective tasks for outbound content, direct loopback routing, paid diagnostic filtering and private storage. Handle existing data paths under an agreed policy. Keep the frozen contracts and rerun full controlled acceptance.
2. Review byte-limit semantics and implement QAR-05 with the existing HTTP compatibility shapes. Retest fallback and accounting.
3. Address QAR-06, then QAR-07. Rerun the same datasets and check correctness, consistency and operation counts. Only then consider QAR-08 or targeted startup work.
4. Leave the definition of trusted learning, tool enforcement, strict financial authorization, local-client API/thread ownership and background/research/deployment policies to separately approved design work. Live model verification also needs a separate authorized controlled test.

Keep the three stores, durable pre-call request, usage accounting, audit history, permission hard limits, permanent CLI and provider-neutral runtime. Do not introduce cache, summarization, extra inference, asynchronous machinery, speculative abstractions or a cross-store migration for these findings. M3 remains outside this review.
