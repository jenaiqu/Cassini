Install SKEVRO → open the shortcut → select and test a model → start using Quasar.

That is the intended installed workflow. This checkpoint contains the source and Windows installer recipe. There is no built Windows installer from this Linux session. [Windows build and clean-machine acceptance](docs/SKEVRO_DESKTOP.md)

## Done

Started from clean local `main` at `62774bd`. Checkpoint `5eed16e` adds the native SKEVRO shell, existing Core integration, model onboarding, workspaces, dockable technical console, persistent layout, Windows launcher and installer recipe. Checkpoint `f14f7cf` ties the boot reveal to Core readiness and animation completion. This documentation checkpoint records the result.

SKEVRO reads real operations, audit, Knowledge Web, missions, checkpoints and research data. It uses the same model settings and conversation storage as the CLI. Native Linux GUI tests exercised onboarding with a deterministic model server, console docking, corrupt layout recovery, startup failure and retry, and lock recovery after process termination.

## Blocked

Windows compiler and runtime acceptance were unavailable. No installer binary, actual shortcuts, Windows upgrade or clean-machine launch were verified. No live model inference ran. Console docking supports bottom and right. General docking and floating panels remain open. Approval history and details are visible, with authority changes remaining in the trusted owner CLI. Signed updates require signing infrastructure and Windows verification. The app connects to existing inference runtimes. It has no runtime installer, downloader or auto-launcher.

## Test result

```text
797 passed, 6 skipped in 29.39s
808 passed, 6 skipped in 33.08s
All checks passed!
```

The final run used isolated Linux X11. All 11 new desktop cases passed. Six Windows-only baseline tests skipped. Ruff, compilation, Core/tools/desktop size checks and CLI version smoke passed. All 157 existing Core, test and spec files matched the starting revision byte for byte. The local working tree is clean after the documentation checkpoint.

## Deviations

Uses Tk with Quasar in-process. Tauri's Rust and WebKitGTK toolchain was unavailable locally. The Inno Setup recipe packages the windowed Python executable and dependencies with per-user shortcuts. It must be built on Windows and validated there. Layout state is presentation-only. The existing owner, worker and Stage 3 gates are preserved.

## Questions for the architect

Build and sign the installer on Windows 11 x64. Run the documented no-developer-tools acceptance scenario with an approved installed 6B+ model and disposable profile. Then address the trusted update channel and future desktop owner-consent design.
