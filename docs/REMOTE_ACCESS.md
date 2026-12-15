# Remote access without installing Gnome Deck on the destination

Keep the assistant, trusted checkout and optional Python 3.10+ runtime on your controller (e.g. your laptop). The destination is a separately verified server or VM. No Codex, Gnome Deck, Python package, uploaded script or resident agent is needed on it for the fixed Linux SSH snapshot. Existing remote connectivity, credentials and permissions are prerequisites, not provided or created by Gnome Deck.

| Method | Intended use | Current implementation |
|---|---|---|
| OpenSSH to Linux | Headless non-production server or VM | Fixed operator-run numeric snapshot; no destination installation |
| Other approved SSH | Native, version-specific commands | Operator-run guidance only; no generic command runner |
| RDP | Windows desktop or server GUI | Existing approved client; operator-run by default; eligible ordinary personal/lab Windows settings only under the existing native client policy |
| Hypervisor console | VM guest setup and recovery | Existing approved console, e.g. Hyper-V VMConnect; no host/guest power or snapshot executor |
| Production or managed systems | Administrator-controlled operations | Advisory only; use approved runbooks and access infrastructure |

## SSH access profiles

Ask the operator or administrator for the complete, verified access policy for this exact destination. Do not infer it from connectivity, an old profile or a failed login. Choose a profile explicitly before any network operation; no default is used for a real helper read. Prefer an existing approved private VPN where available; if a temporary access gate is needed, authenticated, replay-resistant SPA is generally preferable to a fixed port-knock sequence. Support traditional knocking for existing infrastructure, and combined layers when required, not as a universal requirement. A fixed sequence is observable and replayable, and additional layers can increase lockout risk. [S-KNOCK-CLIENT] [S-FWKNOP-FEATURES] [S-FWKNOP-FAQ]

| Profile | Required order before the fixed SSH read |
|---|---|
| `ssh` | SSH only, if explicitly permitted on the approved network |
| `knock_ssh` | Port knocking, SSH |
| `spa_ssh` | SPA, SSH |
| `knock_spa_ssh` | Port knocking, SPA, SSH |
| `vpn_ssh` | Approved VPN, SSH |
| `vpn_knock_ssh` | Approved VPN, port knocking, SSH |
| `vpn_spa_ssh` | Approved VPN, SPA, SSH |
| `vpn_knock_spa_ssh` | Approved VPN, port knocking, SPA, SSH |

These are controller-side operator workflows, not independently enforced network authentication. Use existing, supported, administrator-approved VPN and authorization clients; for example, the `knock` and `fwknop` clients where already approved and compatible. Do not install them merely because they are named here. If software installation is necessary, follow the indexed software-security review first; verify exact versions, advisories, compatibility, integrity, licensing and local policy. No third-party code or client is bundled. The helper does not launch these clients or generate authorization packets, read their configurations, manage credentials, configure the destination or inspect firewall rules. Perform these steps independently using the administrator's private instructions and native clients. Never enter a knock sequence, SPA key, VPN credential, private SSH key, secret-bearing command or private configuration in Gnome Deck, chat, logs, the repository or a shared terminal transcript. Use the approved secret storage and client-specific input methods; do not assume arbitrary command-line arguments or shell history are private.

The helper prints the reviewed SSH command and selected profile, then asks for READ (authorization for this exact operation and profile). For each required layer it pauses while you use the approved client outside the helper. Type VPN READY after verifying the approved route, KNOCK READY after completing the configured knock, and SPA READY after sending the authorized SPA request as applicable, in the prompted order. Confirm that all required access windows are still valid for the same authorized source address, target and SSH port. A native client's successful send is not proof of server acceptance. If any step is denied, fails, is uncertain, expires or needs a different order, stop; do not substitute a direct connection, change profiles, probe ports, retry blindly or broaden the source/port scope. Use the approved operator workflow for managed paths or other orders. The fixed helper makes at most one SSH attempt, with strict host-key checking and public-key authentication regardless of selected profile. Its prompts are attestations only; they cannot discover or prove the server's actual policy, VPN routing or a firewall grant. The firewall/approved gateway is responsible for enforcement and expiry. The helper never initiates an automatic retry, reconnect or access renewal. On success or failure, verify expiry according to the administrator's procedure; close only task-owned idle VPN connections when safe.

### Combining port knocking and SPA safely

If an administrator wants both gates, require actual AND semantics at the enforcing firewall or gateway. Do not configure two independent rules that each grant SSH access (OR semantics); do not assume a successful client sequence proves both layers are required. The knock stage must not alone grant SSH access. The SPA stage must require authenticated encryption, replay/age protection and the currently valid knock authorization for the same permitted source and target; restrict the grant to the required service and expire it server-side. If a VPN is required, ensure the authorized route and firewall policy restrict the relevant traffic to that VPN. Keep SSH public-key authentication, host identity checks and least privilege; these gates are not a replacement for them or necessarily independent MFA factors.

Treat deployment and changes to these rules as security-sensitive administration outside this repository's execution authority. No generic firewall configuration or privileged automation is shipped. Keep an independently verified recovery console, maintenance window and documented restoration plan. Before using a new or changed combined policy, the administrator must test on a disposable VM/lab network: neither gate, knock alone, SPA alone, wrong order, expired knock, expired SPA, replayed or invalid authorization, wrong source/target, and the valid full sequence. Only the valid full sequence may admit a new SSH connection. Include the relevant IP families, NAT/source-address changes and VPN path, verify automatic expiration even if the client dies, and account for established sessions separately from new connections. Do not test by probing unowned or production systems. If the policy cannot be established or its negative tests fail, do not use or deploy the new combined workflow; retain the existing approved access path without weakening its controls.

## SSH snapshot: first use

On the controller, follow [BOOTSTRAP.md](../BOOTSTRAP.md) for a trusted checkout. Verify the destination is a supported non-production Linux machine with existing SSH access, a POSIX-compatible login shell, /proc, GNU timeout at /usr/bin/timeout, /bin/sh, awk, uname and getconf. Verify the OpenSSH client on your controller (the helper resolves ssh from PATH). Use a previously verified host key in OpenSSH's normal trusted known_hosts sources, a permitted ordinary account, a pre-existing private network or approved direct route, and an available key identity. Obtain the expected fingerprint independently from the administrator or known-good console before trust; never accept unknown or changed keys to make the helper run.

The direct helper deliberately ignores SSH configuration files to avoid unexpected commands, proxying, forwarding and session reuse. It is not suitable for managed access requiring configuration, bastions, custom aliases, mandated client policies, or interactive authentication. Never use it to bypass any of these. In those cases use the approved operator workflow instead. It uses public-key authentication, existing default identity files or the local agent, no agent forwarding, strict host-key checking, no automatic host key updates or port forwarding. It does not configure SSH, grant privileges, discover hosts, transfer credentials, or open a persistent tunnel.

From the trusted checkout on the controller, with an already available supported Python interpreter, first run a safe synthetic plan. This does not start SSH or access the network:

```text
python -m gnome_deck.remote_read --host vm.example.org --user operator --profile vpn_knock_spa_ssh
```

You should see a JSON plan with mode plan_only, the exact command, selected access_profile, ordered operator_steps and transport options. A plan without --profile remains offline but has no selected policy; it cannot be used for a real read without an explicit profile. The example host is illustrative, not a connection target. Keep the plan private because it includes the endpoint and account.

For an actual read, run the helper yourself from an independent trusted terminal. On Windows PowerShell, enter your verified private target and account in the local prompts (port 22 is the default):

```powershell
$target = Read-Host "Verified Linux host"
$account = Read-Host "Authorized ordinary account"
$profile = Read-Host "Exact approved access profile from the table"
python -m gnome_deck.remote_read --host $target --user $account --profile $profile
python -m gnome_deck.remote_read --host $target --user $account --profile $profile --read
```

On Linux/macOS with Bash or Zsh (use python3 if that is the verified interpreter):

```sh
printf 'Verified Linux host: '; read -r target
printf 'Authorized ordinary account: '; read -r account
printf 'Exact approved access profile from the table: '; read -r profile
python3 -m gnome_deck.remote_read --host "$target" --user "$account" --profile "$profile"
python3 -m gnome_deck.remote_read --host "$target" --user "$account" --profile "$profile" --read
```

Use the selected project-local interpreter instead if you already created its environment. Specify --port on both commands if the verified endpoint uses a different port. Read the actual command, verify the executable path, endpoint and complete policy again, and type READ only if you approve this exact read. Follow the selected access profile's additional operator prompts above. Missing profile, declined or incomplete confirmations and noninteractive invocation refuse before SSH. The prompt sequence is not verification of the server-side policy. Ctrl+C cancels the local process. The fixed remote command uses an eight-second GNU timeout with a two-second kill grace; the controller bounds waiting to about twenty seconds and captures at most 4 KiB plus one byte for overflow detection. It creates no remote script or persistent state intentionally, but an ordinary SSH session may be logged by the server, and a compromised/unresponsive target can violate expected remote execution behavior. The helper is not an independently enforced authorization boundary. It makes no automatic retries, emits no raw SSH error/remote text, and does not invoke sudo or write settings.

On success the local JSON contains online CPU count as reported, memory total/available bytes, uptime seconds, boot epoch seconds and a reboot hint. Missing available memory is null, not zero. The reboot hint checks /run/reboot-required only; not_observed does not mean restart is unnecessary. Verify OS/distribution-specific update guidance. These are the target kernel's reported values, not proof of physical hardware, VM allocation, cgroup limits or update success. Review the numeric summary locally and share only necessary fields; boot time may be sensitive. The output excludes the host, account and command text. Failure exits 2 and provides no partial observation; investigate host trust, access, shell or supported commands independently rather than weakening checks.

The helper does not support Windows SSH shell quoting, arbitrary SSH commands, file copies, monitoring loops, elevated operations or reboot. Windows OpenSSH can use different default shells; select appropriate native read commands only in an approved operator session. [S-WIN-SSH-SHELL] A narrow read in a verified Windows PowerShell session, for example, is:

```powershell
Get-CimInstance -ClassName Win32_OperatingSystem -Property LastBootUpTime,BuildNumber | Select-Object LastBootUpTime,BuildNumber
```

It shows last boot time and OS build as reported; verify the exact target, grant separate read consent and review before sharing. [S-WIN-BOOT]

## Existing remote desktop or VM console

Use the trusted native RDP client on the controller or an already approved hypervisor console. For Windows Remote Desktop Connection, open it from Start, enter the independently verified approved host, verify the certificate/identity and authenticate yourself. Keep Network Level Authentication enabled and use the approved VPN/gateway/private network; do not expose RDP or SSH directly to the Internet or disable security. Avoid unnecessary clipboard, drive, microphone and device redirection. [S-RDP] [S-RDP-PROTOCOL]

For Hyper-V, select the exact guest in Hyper-V Manager and use Connect (VMConnect). A console can support guest setup before guest network access exists. Verify there is no other user whose session would be taken over, and use the hypervisor's documented input-release control. Guest console access is not permission to change the host, guest hardware, networking, checkpoints or power state. [S-VMCONNECT] Other hypervisors require their current official instructions. No generic VM API or GUI automation is bundled.

The assistant must verify its real computer-use capability, target session, focus and explicit scope before eligible personal/lab Windows settings. All server administration, production, Linux/macOS writes and unsupported GUI changes remain operator-performed. In-game graphics, audio and performance through RDP can differ from the physical/guest console; do not compare them as equivalent by default. After verification, close task-launched games gracefully unless the user wants them open or they were already open, and disconnect only task-owned idle connections. Disconnecting an RDP session is not logging off or shutting down a machine.

## Restart planning and recovery

Use the indexed [restart module](../info_for_ai/system/restart.md) for updates or measurements requiring a restart. Establish whether the restart is required, recommended, unnecessary or unknown. A system, service or VM restart always requires separate specific approval and is operator-performed. Check saved work, affected users/jobs, maintenance window, recovery access, and health checks before proceeding; don't issue a reboot over the only access path if recovery is uncertain. Prefer a normal guest restart rather than host reboot or forced power-off. In Windows use Restart rather than relying on shutdown when a complete reboot is needed. [S-WIN-FAST-START] [S-WIN-RESTART-POLICY]

Retain a private resumption note, reconnect through the trusted path and verify actual target/session, boot evidence, active versions and workload/service health. Use equal restart and warm-up conditions for baseline and candidate, or report the comparison as confounded. Do not infer update completion or reboot success from a lost connection.

## Verification and limits

Run from the controller checkout:

```text
python -m unittest discover -s tests -p test_remote_read.py -v
python -m gnome_deck validate
python -m unittest discover -s tests -v
```

The tests exercise the fixed transport arguments, input validation, strict output parsing, bounded subprocesses, all eight profile orders, offline plans, missing/declined steps and single-attempt failure behavior, not actual authorization packets, a firewall, real SSH, GUI sessions or production acceptance. Before adopting the pilot operationally, use an authorized disposable Linux VM and confirm host-key refusal, ordinary account access, output bounds, failure/cancellation, no unexpected files, and pre/post reboot verification. Do not claim remote acceptance until observed.
