## Done

- `bd2fa0f` packaged the approved SKEVRO archer. The startup display uses all 88 columns and 44 rows and scales its glyphs as the window resizes. Reduced motion and Skip show the approved final pose. On fast starts the workspace takes over as soon as the Core is ready.
- The header and native window use an archer mark. Windows Setup, the installed executable and its shortcuts use a seven-size icon derived from the approved archer.
- `7652382` pinned the Windows 0.0.3 test build to this candidate. Windows Server 2022 built and tested the installer and verified startup assets in the installed bundle.
- The offline preview tool now reads the same assets and timing as the desktop.

The downloaded `SKEVRO-0.0.3-Setup.exe` matched the artifact's SHA-256 manifest.

```text
0aae54863e2bfab023fa42211d65fc0debebb5f8a1d597ca111649305757ce57
```

[Windows installer](https://github.com/jenaiqu/Cassini/actions/runs/48223492318/artifacts/16247046052) · [Build logs](https://github.com/jenaiqu/Cassini/actions/runs/48223492318) · [Desktop instructions](docs/SKEVRO_DESKTOP.md#ascii-archer-identity)

## Blocked

Native Windows 10 and 11 client startup visuals, shortcut appearance, upgrades and live-model inference still require a workstation test. The Windows installer is unsigned.

## Test result

Linux X11 full regression

```text
846 passed, 6 skipped in 48.27s
```

Windows Server 2022 targeted regression

```text
77 passed, 5 skipped in 42.88s
```

Local startup checks verified exact preservation of the approved text, composition at two window sizes, Skip, the reduced-motion first frame, the live startup log and header icon. Ruff, size checks, compilation, workflow lint and frozen-file comparisons passed. Existing tests and specs are unchanged. The Windows runner verified bundled assets, installer metadata, installation, shortcut targets, bundled Core, uninstall and profile preservation.

## Deviations

The smallest Windows icons use a tonal silhouette. The desktop startup artwork retains every glyph and displays a bounded 1.64-second animation concurrently with the Core. A fast workspace launch can end the animation early.

## Questions

Validate the branded installer and startup visuals on the target Windows client using the existing clean-machine checklist.
