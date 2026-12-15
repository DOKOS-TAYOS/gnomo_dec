# Remote access without installing Gnome Deck on the destination

Keep the assistant, trusted checkout and optional Python 3.10+ runtime on your controller (e.g. your laptop). The destination is a separately verified server or VM. No Codex, Gnome Deck, Python package, uploaded script or resident agent is needed on it for the fixed Linux SSH snapshot. Existing remote connectivity, credentials and permissions are prerequisites, not provided or created by Gnome Deck.

| Method | Intended use | Current implementation |
|---|---|---|
| OpenSSH to Linux | Headless non-production server or VM | Fixed operator-run numeric snapshot; no destination installation |
| Other approved SSH | Native, version-specific commands | Operator-run guidance only; no generic command runner |
| RDP | Windows desktop or server GUI | Existing approved client; operator-run by default; eligible ordinary personal/lab Windows settings only under the existing native client policy |
| Hypervisor console | VM guest setup and recovery | Existing approved console, e.g. Hyper-V VMConnect; no host/guest power or snapshot executor |
| Production or managed systems | Administrator-controlled operations | Advisory only; use approved runbooks and access infrastructure |

## SSH snapshot: first use

On the controller, follow [BOOTSTRAP.md](../BOOTSTRAP.md) for a trusted checkout. Verify the destination is a supported non-production Linux machine with existing SSH access, a POSIX-compatible login shell, /proc, GNU timeout at /usr/bin/timeout, /bin/sh, awk, uname and getconf. Verify the OpenSSH client on your controller (the helper resolves ssh from PATH). Use a previously verified host key in OpenSSH's normal trusted known_hosts sources, a permitted ordinary account, a pre-existing private network or approved direct route, and an available key identity. Obtain the expected fingerprint independently from the administrator or known-good console before trust; never accept unknown or changed keys to make the helper run.

The direct helper deliberately ignores SSH configuration files to avoid unexpected commands, proxying, forwarding and session reuse. It is not suitable for managed access requiring configuration, bastions, custom aliases, mandated client policies, or interactive authentication. Never use it to bypass any of these. In those cases use the approved operator workflow instead. It uses public-key authentication, existing default identity files or the local agent, no agent forwarding, strict host-key checking, no automatic host key updates or port forwarding. It does not configure SSH, grant privileges, discover hosts, transfer credentials, or open a persistent tunnel.

From the trusted checkout on the controller, with an already available supported Python interpreter, first run a safe synthetic plan. This does not start SSH or access the network:

```text
python -m gnome_deck.remote_read --host vm.example.org --user operator
```

You should see a JSON plan with mode plan_only, the exact command and transport options. The example host is illustrative, not a connection target. Keep the plan private because it includes the endpoint and account.

For an actual read, run the helper yourself from an independent trusted terminal. On Windows PowerShell, enter your verified private target and account in the local prompts (port 22 is the default):

```powershell
$target = Read-Host "Verified Linux host"
$account = Read-Host "Authorized ordinary account"
python -m gnome_deck.remote_read --host $target --user $account
python -m gnome_deck.remote_read --host $target --user $account --read
```

On Linux/macOS with Bash or Zsh (use python3 if that is the verified interpreter):

```sh
printf 'Verified Linux host: '; read -r target
printf 'Authorized ordinary account: '; read -r account
python3 -m gnome_deck.remote_read --host "$target" --user "$account"
python3 -m gnome_deck.remote_read --host "$target" --user "$account" --read
```

Use the selected project-local interpreter instead if you already created its environment. Specify --port on both commands if the verified endpoint uses a different port. Read the actual command, verify the executable path and endpoint again, and type READ only if you approve this exact read. Anything else declines; noninteractive invocation refuses. Ctrl+C cancels the local process. The fixed remote command uses an eight-second GNU timeout with a two-second kill grace; the controller bounds waiting to about twenty seconds and captures at most 4 KiB plus one byte for overflow detection. It creates no remote script or persistent state intentionally, but an ordinary SSH session may be logged by the server, and a compromised/unresponsive target can violate expected remote execution behavior. The helper is not an independently enforced authorization boundary. It makes no automatic retries, emits no raw SSH error/remote text, and does not invoke sudo or write settings.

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

The tests exercise the fixed transport arguments, input validation, strict output parsing, bounded subprocesses and offline/declined read behavior, not a real SSH connection, GUI session or production acceptance. Before adopting the pilot operationally, use an authorized disposable Linux VM and confirm host-key refusal, ordinary account access, output bounds, failure/cancellation, no unexpected files, and pre/post reboot verification. Do not claim remote acceptance until observed.
