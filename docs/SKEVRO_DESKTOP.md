# SKEVRO desktop

**Install SKEVRO → open its shortcut → discover and select a model → test it → start using Quasar.**

This is the intended Windows workflow. The checkout includes desktop source and the Windows build recipe. No Windows installer was built or run during this Linux session.

## Using an installed build

1. Run `SKEVRO-0.0.1-Setup.exe` and leave the optional desktop shortcut selected. The Start menu shortcut is always installed.
2. Open **SKEVRO**. It starts the Quasar Core inside the application and opens the previous workspace or first-run model setup.
3. If you already have a running Ollama service, choose **Discover**, select an installed model, choose **Use model**, and select **Test**. For an existing llama.cpp server, choose **llama.cpp** before discovery. The desktop uses each supported runtime's default loopback port.
4. If Ollama is missing, **Get Ollama** opens its official Windows download page. Runtime installation and model downloads are separate, explicit actions. SKEVRO can finish setup without either.
5. Open **Core** and send a message. Use **Operations** to inspect jobs and approvals, **Knowledge** to inspect real evidence and relationships, and **Projects** to review missions, checkpoints and research. Use **Systems** to change or disconnect a model.

Use Ctrl+K for navigation, Alt+1–5 for workspaces, and Ctrl+` for the console. Drag the console divider to resize it. **Dock** moves it to the right or bottom, and Ctrl+Shift+M expands it. The **Code** tab shows labelled historical source excerpts. **Events** polls real scoped audit records after a project is loaded in Operations. **Terminal** accepts a fixed list of read-only commands. The shell restores the last workspace, conversation, console tab and preferred height.

## Architecture and authority

The audit began at `62774bd`. The established architecture and authority decisions are recorded in the M6 architecture, decision register, and M5/M6 boundary. SKEVRO uses the existing provider gateway, Model Manager, authorization, operations, Knowledge Web and SQLite stores. The permanent `python -m cassini` CLI still uses the same files.

Tauri with a Python sidecar was considered. This environment has Tk and no Rust, WebKitGTK or Windows packaging toolchain. The implementation uses Python/Tk with a packaged runtime and one serial worker thread for Core calls. This removes the local network and sidecar lifecycle from the desktop trust boundary. The application includes no listening port, web bridge, argument-to-shell forwarding, or generic process launcher. A per-profile OS lock prevents a second desktop owner and releases when the process exits. Existing CLI processes retain their usual SQLite coordination. A slow inference call must finish or time out before a graceful close.

Core data and the optional legacy TOML use the same profile as the CLI under `~/.quasar`. The separate layout JSON contains only presentation preferences and a conversation reference. A corrupt layout falls back to defaults. Data, registered model files and conversations are outside the installation directory. The application neither enables login startup nor starts the M6 background worker on launch. Approval and grant mutations stay with the existing trusted local-owner CLI. Windows worker/ACL acceptance, paid inference and arbitrary experimental execution remain gated.

## Build on Windows 11 x64

The build host needs Python 3.12 x64 with Tcl/Tk and Inno Setup 6. These are build-host tools. The installer recipe bundles the Python/Tcl/Tk runtime and requires no WebView2, developer tools or separate Quasar server on the installed computer.

From the checkout on the build host:

```powershell
& .\packaging\windows\build.ps1
```

The script pins PyInstaller, verifies SQLite FTS5 and runs the Inno Setup compiler. The expected artifact is `build\skevro-windows\installer\SKEVRO-0.0.1-Setup.exe`. It prints a SHA-256 hash for artifact comparison. A hash alone does not authenticate a release. A production installer requires the release certificate and trusted publisher setup. No signing key or update channel is configured in this repository.

## Clean-machine acceptance

Use a Windows 11 VM or disposable account with no Python, Node.js, Rust or Git installed. Copy in the compiled installer and verify:

- Install without elevation. Open it from the desktop and Start menu. Confirm first-run setup and launch without a model.
- Run the app twice and verify one profile has one desktop owner. Force-close the disposable process, then relaunch and inspect startup recovery.
- Connect an approved, already-installed local model. Test it and send a real chat prompt. Reopen the app and recover the previous conversation, model selection, workspace and console settings.
- With the model runtime unavailable, verify the GUI still opens, shows the failure and can disconnect or retry. With a locked disposable database, confirm the startup error and Retry affordance.
- Seed disposable jobs and evidence with the existing test fixtures on a development host. Inspect project scoping, attempts, audit events, Knowledge graph and checkpoints. Confirm pending approvals cannot be granted through the GUI.
- Test an interrupted installer and reinstall or upgrade over an older test build. Verify shortcuts, file integrity, retained profile state and rollback before distribution. Check cold/warm launch, idle CPU and memory, large-console responsiveness and clean shutdown on the target machine.

## Verified and outstanding

Local verification used Linux with an isolated X11 display and deterministic loopback model responses. Idle Core-ready boot, the GUI model workflow, persistence, crash lock recovery and startup failure/retry have regression coverage. Windows build, launcher, shortcut and clean-machine execution still require native verification. No live model inference was measured.

Current layout support includes a resizable console that docks at the bottom or right, tab groups, maximization and workspace presets. Materials beyond the console remain in their workspaces. Arbitrary panel rearrangement and floating panels are outstanding. Knowledge graphs show a bounded neighborhood and let the user inspect relationships. Approval screens are read-only. Automatic update checking, signed release verification, rollback and installation require a trusted release channel and Windows integration work. The Updates tab exposes version and release availability without accepting unsigned installers.

### Linux timing sample

An isolated X11 smoke created the first profile, reopened it five times in the same Python process and closed each window while idle. First widget/Core readiness took 262.8 ms, warm median took 257.9 ms, and median close and layout save took 5.3 ms. The last window recorded 44,060 KiB process RSS and 19.8 ms process CPU over two seconds of an idle test loop. The fixture included the short boot animation and made no inference requests. These are local widget measurements. Cold packaged Windows startup, sustained console performance on the target workstation, and graceful close during real inference remain unmeasured.
