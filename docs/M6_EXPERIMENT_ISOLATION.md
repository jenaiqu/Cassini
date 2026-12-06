# Experiment isolation and future authorization

M6-02 approves specification and controlled fixtures. The implemented control path accepts only a typed integer oracle and budget bound to an owner-approved multiplication child. It stores mission, grant, objective and revision identity, screens input, deduplicates submissions, records audit and evaluates an existing verified result. The process and network policies are closed. Fixture testing validates that control path. It supplies no evidence about running untrusted software.

A later proposal must define an input manifest of immutable copies, per-step capability and owner approval, credential-free environment, isolated writable output, disabled network, bounded CPU/RAM/disk/process count, monotonic timeouts, cancellation of the entire workload, and cleanup that preserves an auditable disposition. Treat outputs and artifact names as untrusted. Require an explicit verification and export policy. Copying an artifact back into production needs an independent decision. A missing receipt or surviving child keeps the outcome uncertain.

| Candidate | Strengths and limits |
| --- | --- |
| Disposable VM with no shared mounts or networking | Clear host boundary and snapshot cleanup. Memory overhead, virtualization support and host integration require validation. |
| Windows Sandbox or managed Hyper-V guest | Useful Windows-first options subject to edition and virtualization support. Host integration defaults, guest teardown and result retrieval need independent review. Job Objects limit resource groups but do not establish a security boundary on their own. |
| Linux VM or restricted container | VM creates a separate guest kernel. Containers can limit filesystem, resources and networking, while sharing the host kernel and requiring careful host policy and defense in depth. |
| Python virtual environment, temporary directory or subprocess timeout | Useful for dependency isolation, fixture cleanup and test deadlines. They provide no protection against untrusted software reading host files, secrets or network resources. |

Before Stage 3, require a separate owner decision and evidence that a fixture process cannot access host stores or credentials, contact an external destination, outlive cancellation, exhaust host resources or alter production. Define platform-specific acceptance, incident recovery and disabled fallback behavior. No Stage 3 adapter exists in this milestone.

The completion campaign preserved the closed experiment adapter and reran its focused and full regression tests. No new software execution path was introduced. Native startup registers only the fixed background command with an explicit owner opt-in. It does not accept commands from experiment metadata.
