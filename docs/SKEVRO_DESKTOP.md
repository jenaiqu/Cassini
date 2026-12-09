# SKEVRO desktop

**Install SKEVRO → open its shortcut → discover and select a model → test it → start using Quasar.**

## Download a compiled Windows test installer

The unsigned 0.0.6 test build passed an in-place upgrade from 0.0.5 on Windows Server 2022. [Download the compiled test installer](https://github.com/jenaiqu/Cassini/actions/runs/48321226011/artifacts/16294038790) · [Build logs](https://github.com/jenaiqu/Cassini/actions/runs/48321226011) [0.0.6 workstation and acceptance record](SKEVRO_006.md)

1. Open the repository’s **Actions** tab and select **SKEVRO Windows installer (test)**.
2. Open the successful run for the intended commit. In **Artifacts**, download `SKEVRO-0.0.6-Windows-10-11-x64-TEST-<commit>`.
3. Extract the artifact ZIP. It contains the compiled `SKEVRO-0.0.6-Setup.exe` and `SHA256SUMS.txt`.
4. Verify the file’s SHA-256 matches the checksum and the value in the run summary, then run the installer.
5. Keep the desktop shortcut option selected and launch **SKEVRO** from the shortcut or Start menu.

The test installer targets Windows 10 22H2 (build 19045) and later on compatible x64 systems. Run `winver` to check your Windows version. The installed app bundles Python and Tcl/Tk. It requires no local compiler, development environment, or cloud account. The installer includes no model downloads. The acceptance installer is unsigned and Windows SmartScreen may warn about it. Keep Windows protections enabled and follow your device’s policy.

### Trigger or promote a build

A repository writer must first publish the workflow on the default branch with the reviewed application candidate (`1cbbae6`) in its history. Then choose **Actions → SKEVRO Windows installer (test) → Run workflow** and select the branch containing the reviewed commit. The normal GitHub run summary links to the compiled artifact after validation. The workflow also runs for `skevro-v0.0.6` when explicitly pushed. Both triggers produce test artifacts only, with 30-day retention.

To promote a verified artifact, an authorized maintainer should complete the Windows acceptance checklist, create a GitHub Release for the exact tested commit, attach the verified installer and checksum, describe its acceptance and signing status, and explicitly publish the release. If the installer is signed after the test run, verify the signature, regenerate its checksum and retest the signed file before publishing.

CI is configured to run applicable tests, install and uninstall silently on the disposable runner, check shortcuts and profile retention, and exercise bundled Tcl, SQLite FTS5 and Core initialization with Python removed from the executable search path. Installer and uninstall logs are uploaded separately when available. CI runs on Windows Server 2022, which tests installation below the Windows 11 build floor. Clean-machine Windows 10 and 11 GUI, upgrade, SmartScreen and live-model acceptance still require a workstation test.

## Using an installed build

1. Run `SKEVRO-0.0.6-Setup.exe` and leave the optional desktop shortcut selected. The Start menu shortcut is always installed.
2. Open **SKEVRO**. It starts the Quasar Core inside the application and opens the previous workspace or first-run model setup.
3. If you already have a running Ollama service, choose **Discover**, select an installed model, choose **Use model**, and select **Test**. For an existing llama.cpp server, choose **llama.cpp** before discovery. The desktop uses each supported runtime's default loopback port.
4. If Ollama is missing, **Get Ollama** opens its official Windows download page. Runtime installation and model downloads are separate, explicit actions. SKEVRO can finish setup without either.
5. Open **Core** and send a message. Use **Operations** to inspect jobs and approvals, **Knowledge** to inspect real evidence and relationships, and **Projects** to review missions, checkpoints and research. Use **Systems** to change or disconnect a model.

Use Ctrl+K for navigation, Alt+1–5 for workspaces, and Ctrl+` for the console. Drag the console divider to resize it. **Dock** moves it to the right or bottom, and Ctrl+Shift+M expands it. The **Code** tab shows labelled historical source excerpts. **Events** polls real scoped audit records after a project is loaded in Operations. **Terminal** accepts a fixed list of read-only commands. The shell restores the last workspace, conversation, console tab and preferred height.

## Architecture and authority

The audit began at `62774bd`. The established architecture and authority decisions are recorded in the M6 architecture, decision register, and M5/M6 boundary. SKEVRO uses the existing provider gateway, Model Manager, authorization, operations, Knowledge Web and SQLite stores. The permanent `python -m cassini` CLI still uses the same files.

Tauri with a Python sidecar was considered. This environment has Tk and no Rust, WebKitGTK or Windows packaging toolchain. The implementation uses Python/Tk with a packaged runtime and one serial worker thread for Core calls. This removes the local network and sidecar lifecycle from the desktop trust boundary. The application includes no listening port, web bridge, argument-to-shell forwarding, or generic process launcher. A per-profile OS lock prevents a second desktop owner and releases when the process exits. Existing CLI processes retain their usual SQLite coordination. A slow inference call must finish or time out before a graceful close.

Core data and the optional legacy TOML use the same profile as the CLI under `~/.quasar`. The separate layout JSON contains only presentation preferences and a conversation reference. A corrupt layout falls back to defaults. Data, registered model files and conversations are outside the installation directory. The application neither enables login startup nor starts the M6 background worker on launch. Approval and grant mutations stay with the existing trusted local-owner CLI. Windows worker/ACL acceptance, paid inference and arbitrary experimental execution remain gated.

## Build on Windows x64

The build host needs Python 3.12 x64 with Tcl/Tk and Inno Setup 6. These are build-host tools. The installer recipe bundles the Python/Tcl/Tk runtime and requires no WebView2, developer tools or separate Quasar server on the installed computer.

From the checkout on the build host:

```powershell
& .\packaging\windows\build.ps1
```

The script pins PyInstaller, verifies SQLite FTS5 and runs the Inno Setup compiler. The expected artifact is `build\skevro-windows\installer\SKEVRO-0.0.6-Setup.exe`. It prints a SHA-256 hash for artifact comparison. A hash alone does not authenticate a release. A production installer requires the release certificate and trusted publisher setup. No signing key or update channel is configured in this repository.

## Clean-machine acceptance

Use a Windows 10 22H2 or Windows 11 x64 VM or disposable account with no Python, Node.js, Rust or Git installed. Copy in the compiled installer and verify:

- Install without elevation. Open it from the desktop and Start menu. Confirm first-run setup and launch without a model.
- Run the app twice and verify one profile has one desktop owner. Force-close the disposable process, then relaunch and inspect startup recovery.
- Connect an approved, already-installed local model. Test it and send a real chat prompt. Reopen the app and recover the previous conversation, model selection, workspace and console settings.
- With the model runtime unavailable, verify the GUI still opens, shows the failure and can disconnect or retry. With a locked disposable database, confirm the startup error and Retry affordance.
- Seed disposable jobs and evidence with the existing test fixtures on a development host. Inspect project scoping, attempts, audit events, Knowledge graph and checkpoints. Confirm pending approvals cannot be granted through the GUI.
- Test an interrupted installer and reinstall or upgrade over an older test build. Verify shortcuts, file integrity, retained profile state and rollback before distribution. Check cold/warm launch, idle CPU and memory, large-console responsiveness and clean shutdown on the target machine.

## Verified and outstanding

Local verification used Linux with an isolated X11 display and deterministic loopback model responses. Idle Core-ready boot, the GUI model workflow, persistence, crash lock recovery and startup failure/retry have regression coverage. The Windows CI results and outstanding clean-machine checks for the latest candidate are recorded below. No live model inference was measured.

Current layout support includes a resizable console that docks at the bottom or right, tab groups, maximization and workspace presets. Materials beyond the console remain in their workspaces. Arbitrary panel rearrangement and floating panels are outstanding. Knowledge graphs show a bounded neighborhood and let the user inspect relationships. Approval screens are read-only. Systems → Updates checks for official releases at the owner's request and can hand a verified installer to Windows Setup. [Updates and rollback](SKEVRO_UPDATES.md)

### Linux timing sample

An isolated X11 smoke created the first profile, reopened it five times in the same Python process and closed each window while idle. First widget/Core readiness took 262.8 ms, warm median took 257.9 ms, and median close and layout save took 5.3 ms. The last window recorded 44,060 KiB process RSS and 19.8 ms process CPU over two seconds of an idle test loop. The fixture included the short boot animation and made no inference requests. These are local widget measurements. Cold packaged Windows startup, sustained console performance on the target workstation, and graceful close during real inference remain unmeasured.

## Hardening sprint

- **Core** restores the last conversation when the current desktop request finishes. A failed send returns the prompt to an empty composer. Ctrl+F searches the visible conversation. Ctrl+A selects text for copying. New responses follow the bottom when it is visible, and keep the viewport and selection when you are reading earlier messages.
- **Close** waits for the current Core request. If it finishes a conversation while closing, the desktop saves the conversation reference before releasing the instance lock. Existing background jobs keep their own lifecycle. For a SQLite busy error at launch, let the other Quasar operation finish and use **Retry**.
- **Events** labels local UI actions as Desktop, initial audit records as History, and subsequent audit records as Live, with UTC timestamps on Core records. It reads at most 25 rows per poll and retains 140 entries per tab. A sustained producer can leave the view behind the audit log. **Pause** freezes the displayed snapshot even when you change the filter. **Latest** resumes following open output when you have scrolled back or selected text. Terminal model status shows availability and residency only where reported. Model paths and raw backend errors are excluded from that console output.
- **Layout** saves the last visible position when it fits the current screen. Positions on disconnected displays fall back to normal placement. Changes made in rapid succession share one save. Closing flushes the current layout.

### Sprint performance

Run `python -m tools.skevro_bench` under a Tk display with disposable data. To reproduce the baseline, run the same harness against an isolated checkout of `522d5bd`. The Linux X11 run used Python 3.12.14 and SQLite 3.53.1. Startup used one fresh profile and five reopens in one Python process. Idle measurements used a two-second Tk update loop. Conversation rendering used 40 fixture turns with a 60,000-character display cap. The burst used 500 records and included delivery of the final screen update. Workspace switching cycled through four pages three times. Values are milliseconds unless noted.

| Observation | Before | After |
| --- | ---: | ---: |
| Fresh profile startup | 302.38 | 312.96 |
| Warm startup median | 267.10 | 279.62 |
| Idle process CPU, two seconds | 16.35 | 19.40 |
| Idle process RSS, KiB | 44,132 | 44,172 |
| Idle event-loop update, median / maximum | 0.118 / 1.061 | 0.124 / 2.689 |
| Large transcript render, median | 0.27 | 0.36 |
| Console burst | 49.05 | 5.06 |
| Twelve workspace switches | 85.11 | 18.73 |
| Conversation query, median | 7.96 | 7.32 |

Batching console redraws and coalescing layout saves addressed the measured UI costs. The small local sample shows no startup, idle, rendering, or query speedup. It used no inference and does not measure packaged Windows startup or real Windows responsiveness.

### Windows acceptance checklist for this sprint

1. Build with `packaging/windows/build.ps1` on a supported Windows x64 build host. It checks the Python version and architecture, Tcl and SQLite FTS5, and matching repository version metadata before freezing. Optional `-Icon` accepts a replacement ICO. An absent or structurally invalid ICO falls back to the builder defaults. Verify the generated executable and installer report the same release version and the SHA-256 matches the artifact being tested.
2. On a clean disposable Standard User profile, install and open from both shortcuts. Try a duplicate launch, finish onboarding without a runtime, then recover when an approved runtime becomes available. Repeat with the default icon and with a valid replacement.
3. Create a disposable conversation, change model selection and layout, and back up `~/.quasar` with writers closed. Upgrade over the previous installer and verify the profile remains usable. Check the close-and-reopen path during a pending conversation. Confirm shortcuts are correctly retained or removed.
4. Uninstall the desktop while it is closed, verify its desktop and Start menu entries are removed and the disposable Quasar profile is preserved. Reinstall and reopen the same profile. Repeat with an interrupted upgrade on a VM snapshot. Packaging remains unverified until this procedure runs on Windows.

### Verify an empty local-model reply on Windows

Use a development checkout containing the inference fix, or an installer built from that checkout. Use a Windows build from application candidate `3ac7e56` or later. Earlier SKEVRO 0.0.1 installers predate the fix.

1. With the same Ollama installation and model available, record `ollama --version` and the selected model tag from **Systems → Model setup → Refresh status**. Use a disposable profile for the test.
2. In PowerShell at the updated checkout, run these commands. Replace the sample tag with the actual installed tag. The metadata-only output omits the model's reply and any prompt text.

   ```powershell
   $ProfileDir = Join-Path $env:TEMP ("skevro-inference-" + [guid]::NewGuid())
   python -m cassini --data-dir $ProfileDir models connect --model 'qwen3:8b'
   python -m cassini --data-dir $ProfileDir models profile standard
   $result = python -m cassini --data-dir $ProfileDir models test 'What is 6 times 7?' | ConvertFrom-Json
   $result | Select-Object state, latency_ms, ledger_errors, diagnostics | ConvertTo-Json -Depth 6
   ```

3. Open the updated SKEVRO, check the model and profile used by the desktop, then send `What is 6 times 7?` in a new conversation under the desktop's test account. Expect a visible final answer and one completed turn. Close and reopen to confirm it persists. The standalone Model Test uses less context than a desktop conversation.
4. If chat fails, open the bottom **Diagnostics** tab and capture the JSON line for that send. Report the stage, code, HTTP status, finish reason and token counts along with the Ollama version and model tag. Do not attach prompts, replies, or provider logs.

For managed Ollama, Fast and Standard explicitly request non-streaming output with `reasoning_effort: "none"`. Deep leaves the server's reasoning preference in place. Older runtimes may ignore the option, and models with required thinking may behave differently. A reasoning-only response with the `length` finish reason is reported as `reasoning_limit`. An empty final response remains a failure. The request is not automatically repeated.

## Workstation and startup candidate

The preceding 0.0.2 test build passed unattended installation and uninstall, shortcut checks, bundled Core startup and disposable profile preservation on Windows Server 2022. The full clean-machine Windows 10 and 11 client checks remain pending. [Compiled installer](https://github.com/jenaiqu/Cassini/actions/runs/48215254326/artifacts/16243021172) · [Windows build logs](https://github.com/jenaiqu/Cassini/actions/runs/48215254326)

SKEVRO 0.0.2 keeps the existing Tk and in-process Quasar architecture. Workspace navigation and the bottom console use the same compact controls. **Core** has a resizable session inspector for the selected model, output budget and real turn usage. Ctrl+L focuses the editor. **Find** searches the loaded transcript, and **Latest** returns to the newest message. Open a message or code block's context menu with right-click or Shift+F10 for its copy actions. The loaded page has up to 40 turns. The widget removes old messages in whole units if the page grows past 600,000 characters, and always keeps the latest two messages in full. Earlier conversations and turns stay in Quasar's database. The reply view flags a live response that hit its provider output limit.

Startup performs Core initialization and SQLite reads on the existing worker. Read-only quick checks have a 60 ms progress-handler budget per database and a 250 ms SQLite lock timeout. A budget interruption is displayed as degraded. An integrity failure blocks the workspace and offers Retry. Model checks validate the selected managed route and inspect the loopback runtime's model list. Ollama residency is reported separately. Generation readiness remains unverified until an explicit **Test**. The passive probe cannot hold up workspace opening, launch a provider, load a model or run inference. Select the model status in the bottom bar to repeat the check. Actual startup checks appear in the upper-right corner, below a separate panel of real source excerpts. Startup check records also carry over to Diagnostics.

### ASCII archer identity

SKEVRO 0.0.3 uses the owner-approved ASCII archer on the startup screen and an archer mark in the workspace header and window icon. The executable, installer and Windows shortcuts use a seven-size icon based on the same silhouette. At small icon sizes, the contour keeps the shape legible. The startup canvas keeps all 88 columns and 44 rows and scales the monospaced glyphs to fit.

0.0.4 and 0.0.5 played every frame of the 1.64-second archer sequence before workspace reveal. Core initialization runs alongside it. The workspace opens when both the animation and the required Core checks finish. Source lines appear in the upper right as the animation progresses, above the live startup checks. The saved **Reduce motion** setting shows the final pose without the animation wait. A storage error remains visible and offers Retry.

Run `python -m tools.skevro_archer_preview archer-preview.html` to export the same sequence for offline playback and individual frame inspection.

### Workstation timing

Run `python -m tools.skevro_bench` using a Tk display. The historical 0.0.2 Linux X11 test used Python 3.12.14, SQLite 3.53.1 and disposable profiles. It made zero inference calls. Process startup begins before spawning Python and ends when Tk reports a ready workspace. The fresh-profile process measured **547.46 ms**. Five subsequent processes using the same profile had a **329.90 ms median**. The OS disk cache was warm, and these timings exclude packaging and installer startup.

| Observation | Baseline `c763e58` | 0.0.2 candidate |
| --- | ---: | ---: |
| First workspace in an already-running Python process, ms | 284.46 | 154.42–169.05 |
| Warm workspace median over five reopens, ms | 271.21 | 124.89–135.41 |
| Idle process CPU over two seconds, ms | 16.68 | 18.48–46.17 |
| Idle process RSS, KiB | 44,188 | 44,436–44,480 |
| Median Tk event-loop update, ms | 0.108 | 0.123–0.132 |
| Deliver 500 synthetic console records, ms | 4.78 | 9.43–9.61 |
| Twelve workspace switches, ms | 16.24 | 19.04–19.94 |
| Conversation query median, ms | 5.89 | 5.03–6.20 |

The baseline measured insertion of a single plain-text transcript blob. The candidate renders actual message tags, code spans and copy targets. Rendering the 59,800-character test transcript took 22.64–23.55 ms median across two runs. The workload difference prevents a direct baseline comparison. These samples do not measure Windows client startup, GPU use, live inference or long-running responsiveness.

## Workstation completion in 0.0.5

- Navigation uses a different accent for each workspace. Copper and cyan distinguish speakers. Status and job colors distinguish running, complete, blocked and failed work. The style keeps SKEVRO's high-density layout and ASCII archer.
- Workspace switches ease into place and restore focus to the previous control. New replies briefly accent their speaker label. **Reduce motion** applies to workspace, conversation and startup motion. The Code console shows stationary reference excerpts, separate from live events. The Windows launcher opts into system DPI awareness.
- Core styles list markers, inline code, headings, and literal math expressions. **Remember unsent input on this device** is optional. Windows uses user-scoped DPAPI; Linux requires a private directory and owner-only file. Drafts remain separate from the shared Core stores.
- Selected managed Ollama connections stream visible final-answer text from the actual provider and support **Stop**. Streaming is currently limited to a keyless managed Ollama connection without legacy configuration. Other adapters continue to deliver completed responses. Partial output is transient and discarded when cancelled. The existing Core still owns turn persistence and provider policy.
- Operations exposes creation, latest attempt start and finish times, disposition and audit state. **Queue** and **Cancel job** use the existing scoped job service after confirmation. The CLI remains authoritative for owner approval. Knowledge and Projects retain their actual evidence, relationship and mission views.

[Publishing updates and recovery](SKEVRO_UPDATES.md)

### 0.0.5 before and after timings

Linux X11, Python 3.12.14, SQLite 3.53.1. The same `python -m tools.skevro_bench` harness ran against `202f0cc` and 0.0.5 using disposable profiles. The transcript sample contains 40 turns and 150,801 displayed characters, including one 91,000-character code block. Event timing ends on the debounced screen update. Workspace and panel timing covers dispatch and geometry processing. Startup includes the required archer animation.

| Workload | 0.0.4 | 0.0.5 |
| --- | ---: | ---: |
| First process to ready workspace, ms | 2085.07 | 2095.65 |
| Median across five reopens, ms | 2031.21 | 2059.59 |
| 40-turn rich transcript median, ms | 23.76 | 26.53 |
| 500 events, ms | 9.37 | 9.59 |
| 2,000 events, ms | 8.30 | 8.29 |
| Twelve workspace switches, ms | 19.83 | 23.35 |
| Twenty console open/close cycles, ms | 153.46 | 152.92 |
| Idle process RSS, KiB | 46,568 | 46,344 |
| Process RSS after five transcript renders, KiB | 48,812 | 48,716 |

The new presentation entails a small rendering cost in this sample. The timing does not measure genuine model throughput or Windows client behavior. A native X11 test with a deterministic HTTP fixture checked progressive output, final turn persistence, and discarding an interrupted partial response.

[0.0.6 reconstruction and same-machine benchmark](SKEVRO_006.md)
