## Done

The SKEVRO hardening sprint started from clean local `main` at `522d5bd`.

- `7878d14` preserves the committed conversation when closing during a send, waits for the desktop worker, reports SQLite contention with a retry path, validates the POSIX lock file, and restores on-screen window placement.
- `8410b54` restores failed drafts, adds conversation find and selection, retains the reading position, coalesces layout saves, and batches bounded console rendering. Scoped live events page forward and use labelled, restricted metadata. Model status refresh restores the saved selection.
- `d8102bd` adds Windows build preflight checks, consistent Windows executable and installer version metadata, step-labelled failures, and replaceable icon fallback.
- This closing checkpoint adds the geometry and transcript regressions and records the sprint evidence in the [desktop guide](docs/SKEVRO_DESKTOP.md#hardening-sprint). The local working tree is clean after the checkpoint.

The Linux paired sample measured a 500-entry console burst at 49.05 → 5.06 ms and 12 workspace switches at 85.11 → 18.73 ms. It did not show a startup, idle, render, or query speedup.

## Blocked

This sprint ran on Linux. Windows installer compilation, shortcuts, native duplicate launch, missing-icon fallback, upgrade, uninstall and profile retention still require Windows acceptance. No live-model inference ran. A graceful exit may wait for the existing runtime timeout when inference is in flight. Continuous audit production can exceed the console's bounded polling rate.

## Test result

```text
806 passed, 8 skipped in 33.82s
11 passed in 2.70s
818 passed, 6 skipped in 43.72s
All checks passed!
```

The first result is the headless baseline, including two skipped native GUI tests. The second is the starting desktop suite on isolated Linux X11. The final run used isolated X11, included ten new regression cases, and skipped six native Windows cases. Ruff, compilation, size checks, CLI version smoke and diff checks passed. All 158 existing Core, test and spec files matched the starting checkout byte for byte.

## Deviations

Performance measurements use synthetic Linux fixtures. Window placement is restored only when visible under the current Tk screen dimensions. The GUI keeps its own process lock and leaves existing CLI and scheduler ownership and authorization rules in place.

## Questions for the architect

Run the updated [Windows acceptance checklist](docs/SKEVRO_DESKTOP.md#windows-acceptance-checklist-for-this-sprint) in the disposable Windows environment. Capture installer, upgrade and uninstall evidence independently of the Linux timings.
