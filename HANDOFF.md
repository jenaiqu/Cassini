## Done

- `a2461d4` established the 0.0.5 baseline and recorded the Tk decision and capability map.
- `1f6f60f` rebuilt the native shell, navigation, dock styling, and transcript presentation.
- `60c521f` added searchable conversation history, a wider transcript window, scoped inspector details, related project records, and on-demand resource sampling.
- `bf2a6ea` added filtered Activity with details and export, batched transcript restoration, and an optional full archer intro. By default the workspace opens as soon as the required Core checks finish.
- `31bb07e` added genuine context metrics and content-free UI error feedback. `1cbbae6` fixed the default Operations scope and Windows console auto-follow. `99b5b6a` pinned the Windows installer workflow to the reviewed app.

[Architecture, capability matrix, benchmarks and owner acceptance](docs/SKEVRO_006.md)

Windows Server 2022 installed 0.0.5, upgraded in place to 0.0.6, checked shortcuts and the bundled Core, and verified uninstall and disposable-profile preservation. The downloaded installer matched SHA-256 `61be4ffedd76f6320cf0812bf607cc752426c27bee970f3c258fc171ff62cb78`.

[Installer artifact](https://github.com/jenaiqu/Cassini/actions/runs/48321226011/artifacts/16294038790) · [Windows build logs](https://github.com/jenaiqu/Cassini/actions/runs/48321226011)

## Blocked

Windows client visual acceptance, assistive technologies and mixed-monitor DPI, live Ollama workload and resource measurements, rollback on the target machine, and a real signed update remain unverified. A production signing identity and signed release are still needed. The test installer is unsigned.

## Test result

0.0.5 baseline and 0.0.6 full Linux X11 regression

```text
854 passed, 6 skipped in 54.03s
859 passed, 6 skipped in 50.20s
```

Windows Server 2022 targeted regression

```text
90 passed, 5 skipped in 44.97s
```

The deterministic HTTP GUI check showed genuine progressive output, one committed final turn and no stored cancelled partial. Local screen checks opened Core and Operations and kept critical controls visible at the minimum window size. Ruff, size limits, compilation, workflow lint and frozen-file comparisons passed. Existing tests and specifications are unchanged.

## Deviations

The new brief's startup latency requirement governs the default. **Play the full archer intro at launch** preserves the previous presentation on request. PySide6 was assessed and deferred because the demonstrated work fits Tk. This release continues to scope active streaming and cancellation to managed keyless Ollama. The full history browser remains bounded. Native Windows visuals and performance have separate acceptance gates.

## Questions

Run the Windows workstation checklist, including a true long-model reply and Windows display scaling, with the versioned test installer. Production update validation needs a separately approved signing identity.
