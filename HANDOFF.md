## Done

- `9bb826a` added the SKEVRO 0.0.5 workspace color accents, reduced-motion transitions, stationary reference console, focus restoration, formatted transcript details, and opt-in protected draft recovery. Core now streams final-answer text from keyless managed Ollama sessions and can stop that connection. Other providers keep completed-response delivery. Operations shows audited attempt state and timestamps and exposes confirmed queue and cancel actions through the existing scoped service.
- `e553158` replaced cross-thread socket shutdown with portable, cancellable polling of the HTTP response. The first two Windows runs exposed the blocked read on ordinary close-delimited responses. The cancellation test remained intact.
- `b567fad` pinned the restored Windows acceptance build. The update panel checks official GitHub Releases on request, checks size and SHA-256, requires a valid Authenticode signature, and exits the desktop before handing a verified installer to Windows Setup.

[Publishing signed updates and recovering a previous version](docs/SKEVRO_UPDATES.md) · [Desktop behavior and performance](docs/SKEVRO_DESKTOP.md#workstation-completion-in-005)

The Windows Server 2022 runner installed 0.0.4 and upgraded it in place to 0.0.5. It verified shortcut targets, bundled dependencies, the packaged Core, uninstall and preservation of a disposable profile. The downloaded installer SHA-256 is `1bf6a02c12c3609d06d01edf2b6784a133db78a2f01eded015f3c82a453ce0dc`.

[Windows installer](https://github.com/jenaiqu/Cassini/actions/runs/48226819657/artifacts/16246909589) · [Build logs](https://github.com/jenaiqu/Cassini/actions/runs/48226819657)

## Blocked

No stable SKEVRO release or production code-signing certificate was available. In-app installation of a real signed release remains an owner acceptance item. The acceptance installer is unsigned. Windows 10 client visuals, mixed-DPI monitors, live Ollama generation, and recovery via an older installer remain unverified.

## Test result

Linux X11 full regression

```text
854 passed, 6 skipped in 53.92s
```

Windows Server 2022 targeted regression

```text
85 passed, 5 skipped in 51.70s
```

A native X11 fixture verified intermediate provider output, final reply persistence, and cancellation without storing the partial response. The update checks covered digest mismatches, cleanup, unexpected redirects, signature refusal and a synthetic successful installer handoff. Ruff, file and function limits, compilation, workflow lint and frozen contract comparisons passed. The baseline and candidate both handled 2,000 fixture events in approximately 8 ms in the same Linux X11 test. Rendering the 150,801-character transcript took about 24 ms before and 27 ms after.

## Deviations

Windows enables system DPI awareness. Live streamed text is available for the supported managed Ollama configuration. The GUI does not issue grants, approve actions or launch automatic updates. Signature verification used deterministic fixtures where production credentials were unavailable.

## Questions

Use the release guide to configure a trusted certificate, publish the first signed stable update, and complete the Windows workstation checklist.
