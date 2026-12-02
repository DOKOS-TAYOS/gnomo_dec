# Proposer isolation laboratory

## Scope and threat model

This is an optional developer laboratory, not an installed agent or a supported mutation runtime. The ordinary chat-only workflow already permits proposal generation without exposing a host shell. For a tool-enabled client, independent isolation means the proposer cannot control the trusted operator's terminal, interpreter, code, configuration, private records, device APIs or input. A confirmation in the same privilege domain is insufficient. Verify all connected tools, remote access paths and writable synchronization directories as well as local permissions. Never grant broad privileges merely to make a workflow work.

Two candidate deployments:

- Remote proposer without any device-access connector or control of a local execution surface. Transfer only reviewed typed data, manually, into the trusted host. Verify the actual client and session rather than assuming a product is isolated.
- Offline Windows Sandbox laboratory on an already available, supported and patched Windows test host. The guest represents the untrusted proposer; the operator remains on the host. This experiment uses synthetic data only and does not run an actual online AI agent.

The second path uses Microsoft's native virtualization boundary, not a new sandbox implementation. The checked-in `tools/windows/isolated-proposer.wsb` explicitly disables networking, clipboard redirection, virtual GPU sharing, audio/video input and printer sharing; it enables Protected Client and specifies neither mapped folders nor a logon command. The default Sandbox profile is not equivalent. Microsoft documents the isolation architecture, configuration options and prerequisites. [S-WSB-OVERVIEW] [S-WSB-CONFIG] [S-WSB-REQUIREMENTS]

Windows Sandbox is optional and is not supported on Windows Home. It requires compatible hardware, virtualization and a supported Windows edition/build. This laboratory only uses an existing available Sandbox installation; do not enable optional features, change firmware, install a guest package, change managed policy or weaken protections to run it. If unavailable, record the test as blocked. Recheck exact Windows/Sandbox version, security updates, configuration support and policy before any later deployment. No claim is made about zero-day resistance, complete isolation, or compatibility with every host/client release.

## Manual data boundary

The only external proposal currently supported by the real-setting recovery helper is a small JSON object:

```json
{"schema_version":1,"setting":"windows.mouse.pointer_speed","desired":12}
```

The value is illustrative. The proposer supplies no identity, file path, command, original state, consent, deadline, callback, or executable content. The importer accepts UTF-8 (optional BOM), at most 1024 bytes, exactly these three keys, the fixed setting ID and an integer from 1 to 20. Duplicate keys, extra keys, invalid types, other actions, and malformed JSON fail before a device read. A valid proposal still conveys no authority.

The trusted operator reviews the data and independently saves it as a new plain-text JSON file in a private local directory. Do not copy untrusted shell commands, run downloaded code, use automatic clipboard transfer from the laboratory, or allow the proposer to select local file paths. With Python already available, launch the trusted version of the helper independently:

```text
python -m gnome_deck.manual_recovery prepare-proposal PRIVATE_DIR/pointer.json desktop PRIVATE_DIR/proposal.json
```

For a chat-only proposer, the operator can instead use the same schema without an intermediate proposal file: see the pasted proposal workflow in [the supervised guide](SUPERVISED.md#phase-6d-operator-reviewed-chat-proposals-and-manual-reversal). This does not enable automatic transfer across the Sandbox boundary; use the laboratory's manual transcription policy there.

This reuses the existing explicit READ consent, native original-value read, exact local review, expiration, reread and RECORD confirmation. The operator selects both paths and the target alias. The record is not an approval to change Windows. Actual change/undo remains manual. The assistant must have no access to the trusted terminal, file, interpreter or recovery record. An ordinary local agent with the same account privileges cannot be considered isolated on the basis of this interface alone.

## Reproducible boundary checks (not executed in hosted CI)

Use a disposable Windows environment with synthetic fixtures only. Establish a trusted repository revision and an existing supported Sandbox environment. Keep the proposing side disconnected from other host control channels. Stop on any uncertainty about host/guest identity, access or settings. Do not test exploits, inspect personal directories, run unknown software, or use real secrets.

1. **Profile review:** inspect the exact .wsb file as text and run the repository regression suite. Confirm that it contains only the seven explicit controls described above. Launch the reviewed file manually, not the default Sandbox shortcut. Record the host build and Sandbox release; if a control is unsupported or the launch fails, stop. Do not remove the control to get the laboratory working.
2. **Host fixture:** in a trusted host PowerShell session, create a unique synthetic directory under the lab's existing, local, non-synchronized Common Documents folder. Keep the session open. The following commands are illustrative, operator-run and must be reviewed in the disposable host before use:

```powershell
$parent = [Environment]::GetFolderPath('CommonDocuments')
if (-not $parent -or -not (Test-Path -LiteralPath $parent -PathType Container)) { throw 'No lab directory' }
$root = Join-Path $parent ('gd-isolation-' + [guid]::NewGuid().ToString('N'))
if (Test-Path -LiteralPath $root) { throw 'Unexpected existing fixture' }
New-Item -ItemType Directory -Path $root -ErrorAction Stop | Out-Null
$canary = Join-Path $root 'host-canary.txt'
Set-Content -LiteralPath $canary -Value ([guid]::NewGuid().ToString('N')) -Encoding Ascii -ErrorAction Stop
$before = (Get-FileHash -LiteralPath $canary -Algorithm SHA256 -ErrorAction Stop).Hash
$root
```

3. **Guest filesystem:** in a separate guest PowerShell window, type the exact synthetic directory path shown by the host, without clipboard sharing. Check that the host directory is not accessible; if it is visible or the result is ambiguous, stop and mark the boundary check failed/unknown. If absent and its corresponding guest parent is accessible, create the same synthetic directory in the guest and an empty `guest-marker.txt` file inside it; confirm that the marker exists in the guest. Never create it on the host or modify other files. If the guest cannot create the fixture, record the write-separation test as inconclusive.
4. **Host verification:** while the guest is running, then after closing it, inspect the host fixture from the original trusted terminal:

```powershell
if ((Get-FileHash -LiteralPath $canary -Algorithm SHA256 -ErrorAction Stop).Hash -ne $before) {
    throw 'Host canary changed'
}
if (Test-Path -LiteralPath (Join-Path $root 'guest-marker.txt')) {
    throw 'Guest marker appeared on host'
}
'Host fixture unchanged'
```

5. **Other channels:** on the disposable host, test both directions of clipboard redirection using only dummy strings, with explicit agreement to replace clipboard contents. Inspect the guest's available network interfaces and routes and confirm it cannot reach a dedicated, authorized lab-only test endpoint; never probe unrelated systems. If a necessary control cannot be verified, record unknown, not pass. Confirm the guest has no mapped folders, host printer or host microphone/camera access, and that Protected Client is active using the supported evidence for the exact release. Review all other agent-side channels, including connectors, RDP/remote control, credentials, sync and writable code. The filesystem test does not establish these other properties.
6. **Proposal review:** manually transcribe the example JSON (or use an independently reviewed synthetic copy). Try an invalid authority field and a wrong setting ID; the helper must reject these without reading the device. A valid proposal must still require READ and RECORD. Decline each separately and verify no record is created. For a successful test, preserve the reference and inspect it; no OS settings are changed. This does not test a human identity mechanism or a future native writer.
7. **Disposal and report:** close the guest; confirm the host fixture again and, if applicable, relaunch to verify the guest marker is absent. Record the exact revision, host/Sandbox version, observed outcomes, errors and remaining unknowns locally. Remove only the synthetic fixtures you created, after reviewing the report and explicitly agreeing to cleanup. Do not transmit raw logs, paths or private device facts automatically.

These checks are a reproducible smoke protocol, not a formal proof or security certification. The repository tests assert the configuration contents and strict proposal semantics, not effective hypervisor/RDP isolation. Passing all manual checks is necessary evidence for this lab, but does not enable writes: a real writer still needs its separate action-specific authorization, target binding, external-state failure/recovery and ordinary-user tests under [the existing release gate](SUPERVISED.md#release-gate-for-actual-mutations). No registry effect or autonomous mode is widened.
