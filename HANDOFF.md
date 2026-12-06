## Done

Completed the pre-M6 architecture pass from clean local main at `b8bd78a`. M5 implementation checkpoint `2889f8d` supplies scoped foreground discovery and repair. The M6 package inventory, dependencies, persistence, security, recovery, resource coordination and acceptance criteria are recorded at the final documentation checkpoint.

[Architecture](docs/M6_ARCHITECTURE.md) · [Packages A–J](docs/M6_IMPLEMENTATION_PLAN.md) · [Security and recovery](docs/M6_SECURITY_AND_RECOVERY.md) · [Acceptance](docs/M6_ACCEPTANCE_PLAN.md) · [Decision register](docs/M6_DECISIONS.md)

## Blocked

Actual Windows private-storage and three-store restore acceptance and live evaluation of a 6B-or-larger local model remain open. Unattended startup policy and any expanded software-experiment capabilities need separate owner decisions. These do not block a commissioned local implementation of A–B.

## Test result

```text
726 passed in 20.78s
All checks passed!
```

Both size checks, compilation and whitespace validation passed. The checkpoint is documentation only. Existing production behavior, frozen contracts, tests and dependencies match `b8bd78a`.

## Deviations

The repository uses decision registers in milestone documentation. No standalone charter or ADR directory was present. The dedicated M6 decision register follows that convention. The recommended first worker uses explicit launch, one shared inference slot and existing local read/deterministic capabilities.

## Questions for the architect

Before deployment, decide whether unattended startup is authorized after the target platform passes its gates. Commission Package A separately to begin implementation. Expanded software experiments need separate authority.
