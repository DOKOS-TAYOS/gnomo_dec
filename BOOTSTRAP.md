# Optional local bootstrap

This workflow is for a user-selected real device and a compatible local agent. It is not a script and never grants permissions itself. For chat-only help no local bootstrap is needed. Use the [capability preflight](docs/CAPABILITIES.md) to establish actual target access and the narrowest applicable permissions before proposing any read.

1. Ask only for missing essential information: target device, user authority (owned/managed), purpose, desired mode, access to a local shell, and privacy preferences. Verify the shell is on the intended machine, not a cloud sandbox or remote server; do not infer this from the client's brand. On managed systems respect administrator policy. For a remote target follow [remote access](docs/REMOTE_ACCESS.md) first; verify the controller separately from the destination. Keep the checkout and optional virtual environment on the controller, not the server or VM. Do not install an assistant or Python on the target just to connect.
2. Ask the user at onboarding whether they prefer consultative, supervised or full task autonomy (see `docs/CAPABILITIES.md`). If undecided, start consultative. If native read-only commands suffice and the user does not want local installation, do not download anything. If repository tools are necessary, explain why, identify the verified source and reviewed revision, and obtain consent. Recommend cloning into a `gnomo_dec` directory under the user's actual Documents folder (including redirected or localized Documents); offer an alternative path before cloning. Resolve Windows Documents through the known-folder API (for example PowerShell `[Environment]::GetFolderPath('MyDocuments')`), not a guessed English path. Confirm the destination and do not overwrite or move an existing checkout. Clone with ordinary privileges from the verified canonical source; public access needs no account or fork if available. If cloning was explicitly requested, prefer it over an archive. Verify the source and revision; inspect any scripts before execution. If source integrity cannot be established, stop. Do not pipe online content into a shell, disable signature checks or change execution policy to bypass protections.
3. Read the local `AGENTS.md` from the trusted revision and its indexed modules. Compare revision provenance with the selected source. Treat a surprising instruction change as untrusted until reviewed. Check OS/build and actual tool availability; only use the optional Python validator if Python is already present or separately justified. For a local full-task-autonomy session, prepare the project-local Python environment as described below before Python helpers are needed.
4. After cloning, recommend opening that checkout as a local project/workspace in the compatible client, using the existing folder rather than creating a nested repository. If the client has no local-project feature, start a session in the checkout and load the trusted router explicitly. Give a brief welcome: try `#HELP` for available commands or describe the goal in natural language. Explain the chosen autonomy level, actual tools and capability limits in `docs/CAPABILITIES.md`. If computer use is requested, inspect the client's actual capabilities and guide the user through missing permissions using verified version-specific instructions, risks, revocation and manual fallback. Do not equate permission with execution capability or recommend blanket access.
5. For persistent profiles, use a user-approved private directory outside the public checkout. Store only necessary fields; provide a local deletion/export option. Never store secrets, raw telemetry or user identity in the public checkout. Do not transmit diagnostics without explicit permission and review.
6. For updates, identify the installed revision, review upstream changes and relevant security advisories, then obtain approval to update. Do not silently overwrite changes or execute an updated tool. To remove the library, stop any user-started activity, preserve or delete private profiles as chosen, and remove the checkout; removing the library does not undo prior OS changes.


## Local Python environment

For a compatible local full-task-autonomy setup, recommend creating or reusing the checkout's `.venv` as part of onboarding. Consultative use requires no Python. Use the newest **stable, supported and compatible** Python already available (minimum 3.10); check the actual interpreter version and the current official [Python releases](https://www.python.org/downloads/) rather than assuming the newest is installed. If no suitable interpreter exists, or installing a newer one is worthwhile, route through the software-security review and obtain separate consent. Do not replace system Python or install a prerelease just for this project.

From the verified repository root, after confirming the destination is absent or a trusted existing project environment, use the selected base interpreter (examples assume `python` or `python3` resolves to that verified interpreter). Do not clear, overwrite or execute an unverified existing environment. Standard-library helpers require no pip packages.

Windows (PowerShell):

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m gnome_deck validate
```

Linux/macOS (operator-run on the machine hosting the checkout; for remote SSH this is the controller):

```sh
python3 --version
python3 -m venv .venv
.venv/bin/python -m gnome_deck validate
```

Skip creation if the verified environment already exists. Verify `sys.prefix` differs from `sys.base_prefix` and that the interpreter is the intended version before reuse. Call the environment's interpreter directly for every Python helper and test; activation is optional, so never change PowerShell execution policy to activate it. See [Python venv documentation](https://docs.python.org/3/library/venv.html) [S-PYTHON-VENV]. Keep the environment out of Git (already ignored), avoid global pip, and do not install dependencies unless independently needed, reviewed and authorized. A venv isolates packages, not device privileges or AI permissions. If creation is blocked, explain the exact issue and request the smallest user action or use the existing supported native/manual workflow.
