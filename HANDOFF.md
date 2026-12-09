## Done

- `3b4232f` starts the archer animation once the splash is visible. Normal startup plays all 15 frames with a combined hold of 1.64 seconds. Core and provider checks start concurrently. The workspace opens after the animation and the required Core checks both finish.
- Code excerpts appear progressively in a fixed upper-right panel. A separate lower panel shows live startup checks. Early Core completion, slow Core completion, reduced motion and close during playback were exercised with a disposable X11 profile.
- `6979933` pinned the Windows 0.0.4 test installer to this application revision.

Windows Server 2022 built, installed and uninstalled the test installer and checked the packaged Core and profile preservation. The downloaded executable matched SHA-256 `6c4407caa4a8d2d8e730972e9c613d2bf2e7326513e03598f956af8eb8ae71f0`.

[Installer artifact](https://github.com/jenaiqu/Cassini/actions/runs/48224398300/artifacts/16245874460) · [Build results](https://github.com/jenaiqu/Cassini/actions/runs/48224398300)

## Blocked

Native Windows 10 and 11 client visuals, upgrades and live-model inference still need a workstation test. The Windows acceptance installer is unsigned.

## Test result

Linux X11 full suite

```text
846 passed, 6 skipped in 53.90s
```

Windows Server 2022 targeted suite

```text
77 passed, 5 skipped in 51.15s
```

A normal X11 launch with a ready Core displayed every pose and restored the workspace in 1.80 seconds. The offline preview played all phases on a mobile-size viewport. Ruff, size checks, compilation, workflow lint and frozen-file comparisons passed. Existing tests and specs are unchanged.

## Deviations

Normal startup now intentionally waits for the full display. The **Reduce motion** setting remains available and shows the final pose without the animation wait. Required Core failures remain visible with a Retry action.

## Questions

Use the current installer for Windows client acceptance when ready.
