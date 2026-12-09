# SKEVRO updates

## Update an installed copy

Install SKEVRO 0.0.6 over 0.0.5 using the same destination. Windows Setup uses the same application ID and keeps the Quasar profile under `~/.quasar`. An uninstall is unnecessary.

Once 0.0.6 is installed, open **Systems → Updates → Check for updates**. SKEVRO queries the official GitHub Releases listing only when requested. A newer stable release shows its version, download size and release notes. **Download and verify** checks the package length and GitHub SHA-256 digest, then asks Windows to verify the Authenticode signature and expected SKEVRO version. On approval, SKEVRO saves the workspace, closes its Core session and opens Windows Setup. Follow the wizard using the existing location. No network check runs at startup.

Unsigned test builds remain downloadable from the [Actions build workflow](https://github.com/jenaiqu/Cassini/actions/workflows/skevro-windows.yml). They use the normal Windows Setup wizard and its standard protections. The in-app installer opens only after signature verification. Source and Linux runs can read release notes and open the official release page.

## Publish a bug fix or general update

1. Set the same newer numeric version in `pyproject.toml` and `cassini/__init__.py`. Build the exact reviewed commit using the normal Windows packaging workflow.
2. Sign the reviewed `SKEVRO-<version>-Setup.exe` as SKEVRO with an Authenticode code-signing certificate trusted by the target Windows machine. Verify the signature, rerun installation and upgrade checks on the signed package, and compute its final SHA-256 after signing.
3. In the [official GitHub Releases page](https://github.com/jenaiqu/Cassini/releases), draft a release tagged `skevro-v<version>` against the exact tested commit. Attach the compiled EXE with its original filename and the SHA-256 manifest, and add release notes. Publish as a stable release when ready. A draft, prerelease, Actions ZIP or source archive does not appear as an installable update.
4. From an older installed copy in a disposable Windows account, check for the release, read its notes, then download and install it. Reopen SKEVRO, verify the reported version, and check existing conversations, model selection, and layout.

The GitHub Actions test workflow builds unsigned artifacts and never publishes a release. A production signing identity and the first signed release still need owner setup.

## Recover from an update problem

Cancel Setup before applying changes if the version or destination is unexpected. Keep the previous tested installer and back up the Quasar profile with all writers closed before acceptance testing. If a candidate fails, close SKEVRO and run the last trusted installer using the same location. If an update ever includes a schema change, follow that release's restore instructions and use the matching backup. Never overwrite a live profile. Then check the app version, conversations, model settings and layout.
