## Done

Verified clean local `main` at `384f15c` before implementing the extended campaign.

- `acc72cf` adds the CLI Model Manager through the existing gateway. Commands are `models discover`, `connect`, `select`, `list`, `status`, `test`, `disconnect`, `register`, `remove`, `profile`, `loading`, `warm`, and `unload`. The Ollama and llama.cpp connection paths passed local mock tests.
- `0cbcd72` hardens Windows startup path validation and rechecks conflicting registry state before mutation.
- `cb9b767` retires linked, unstarted background jobs after permanent grant loss.
- `83f18e7` validates saved model endpoints and populated settings privacy, blocks unsupported Windows GGUF path types and removes eager Model Manager imports.

The final Git commit is this documentation checkpoint on local `main`. The working tree is clean.

[Acceptance](docs/M6_ACCEPTANCE.md) · [Model setup](docs/M3_LOCAL_MODEL.md) · [Defect register](docs/M6_SECURITY_AND_RECOVERY.md#extended-campaign-defect-register) · [Performance](docs/M6_PERFORMANCE.md)

## Blocked

Linux only. No native Windows tests were executed and neither Ollama nor llama.cpp was reachable on its default local port. Live 6B+ inference, effective Windows ACL checks, native restore, sign-in and worker recovery remain pending. Existing Windows execution gates and the Stage 3 restriction remain enforced.

## Test result

```text
780 passed, 6 skipped in 23.20s
797 passed, 6 skipped in 29.67s
All checks passed!
```

Final verification included Ruff, both size checks, compilation, disposable CLI smoke, and 99 protected baseline files matching byte for byte. The full suite included backup/restore, migrations, concurrency and authorization regressions. Six tests require native Windows.

## Deviations

Managed selection applies to new chat CLI sessions. It uses one local target while active and restores legacy chat routing on disconnect. GGUF records paths and metadata. An external server supplies inference and remains responsible for compatibility and file identity. Loading controls use explicit Ollama requests. Benchmarks measured CLI startup without inference.

## Questions for the architect

Next assignment is the disposable Windows workstation acceptance drill and live evaluation of an approved, installed 6B+ model. [M7 handoff dependencies](docs/M6_IMPLEMENTATION_PLAN.md#m7-handoff-dependencies)

**M6 PARTIALLY COMPLETED — REMAINING WORK DOCUMENTED**
