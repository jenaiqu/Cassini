## Done

Added the SKEVRO Windows x64 acceptance workflow on local `main` from `4fcfe72`. The workflow checks out the run commit and verifies the SKEVRO and Core source matches that candidate. It runs on GitHub-hosted Windows 2025, verifies Inno Setup 6.4.3 against its pinned SHA-256, uses hash-locked build and test dependencies, and calls `packaging/windows/build.ps1`.

The job is configured to check version metadata, silently install in a disposable runner, verify bundled dependencies and shortcuts, run an isolated packaged Core smoke test, uninstall, and check profile preservation. A successful run uploads the unsigned test installer and `SHA256SUMS.txt`. Setup and uninstall logs are uploaded separately when available. Public releases require a separate maintainer action.

[Download and release procedure](docs/SKEVRO_DESKTOP.md#download-a-compiled-windows-test-installer)

## Blocked

The connected GitHub account has read access to `jenaiqu/Cassini`. The repository had no branches or workflows when checked. No Windows runner was started and no SKEVRO setup binary, Windows logs or installer checksum were produced. A repository writer needs to publish the checkpoint and run **SKEVRO Windows installer (test)**. Clean-machine GUI, upgrade and live inference remain Windows acceptance tasks.

## Test result

```text
821 passed, 6 skipped in 38.50s
All checks passed!
```

The full suite ran on Linux X11 and skipped six Windows cases. Ruff, compilation, all repository size checks, actionlint and PowerShell parsing passed. The pinned Inno download and Windows x64 wheel hashes were verified. Existing Core, desktop application, tests and spec files match the candidate.

## Deviations

An opt-in packaging smoke command opens a disposable profile and exits with a status code. Normal GUI launch follows the existing path. No signing configuration or release publishing was added.

## Questions for the architect

Import the local checkpoint, including the candidate history, into the default branch using a repository writer account. Run the test workflow and use its summary link to obtain the artifact.
