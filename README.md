# Gnome Deck

A Windows-first, provider-independent AI instruction library for configuring, diagnosing, maintaining and optimizing computers and applications. MIT-licensed project code and documentation; no AI service, subscription, GitHub account or installed third-party tool is required for public-reference use.

**Status: initial development snapshot, not an installed or validated autonomous agent.** The canonical repository is [DOKOS-TAYOS/gnomo_dec](https://github.com/DOKOS-TAYOS/gnomo_dec). It is public; actual anonymous retrieval depends on the client and network. This snapshot does not contain an installer, a privilege broker, an automatic optimizer or a supported mutation runtime. The development-only Windows pointer-speed executor is present in source but disabled; see the [execution contract and acceptance gate](docs/SUPERVISED.md#development-only-native-pointer-executor).

## Start here

- **Chat only:** follow [PUBLIC_PROJECT_INSTRUCTIONS.md](PUBLIC_PROJECT_INSTRUCTIONS.md) with authorized repository access or the small, reviewed manual snapshot described there. The assistant retrieves only the files needed for your task. You perform any device changes yourself.
- **Local agent:** follow [BOOTSTRAP.md](BOOTSTRAP.md). Recommend cloning into the user's Documents folder or a chosen alternative, then opening the checkout as a local project/workspace. Start with `#HELP` or natural language and choose consultative, supervised or full task autonomy. Eligible reversible Windows UI changes can use the client's actual authorized computer-use tools; the repository itself has no enabled write executor. Do not grant blanket administrator rights.
- **Learn or customize:** read [docs/USER_GUIDE.md](docs/USER_GUIDE.md), [docs/SPECIFICATION.md](docs/SPECIFICATION.md), and [docs/MAINTENANCE.md](docs/MAINTENANCE.md).

## Examples

`#HELP` lists available instruction routes. `#SETUP Configure my new Windows PC for work and games`. `#DIAG My PC becomes slow when gaming`. `#OPTIMIZE Warframe for stable frame times while keeping good graphics`. `#TRANSFER desktop; Steam Deck; Warframe`. `#SOFTWARE PresentMon` investigates a software choice before installation. Natural language works too.

These are assistant instruction routes, not executable OS commands. They do not grant permission to access or change a device. For game graphics and audio, Gnome Deck researches title-specific permissions before selecting a documented preference file, official external interface, OS/driver setting or game menu; uncertain methods fall back to supported manual controls. Beyond-menu options require exact affirmative support and separate approval. See the [game settings workflow](info_for_ai/application/optimize.md#game-settings-research-permissions-before-selecting-an-interface). No general file-write executor is provided.

## Local development (optional)

Python 3.10+ and its standard library are enough to validate the instruction package and resolve compact routes; no pip install is needed. The chat mode does not require Python. For local full task autonomy, prepare and reuse the checkout's ignored `.venv` using [the local bootstrap](BOOTSTRAP.md#local-python-environment).

```sh
python -m gnome_deck validate
python -m gnome_deck route "#OPTIMIZE Warframe at 60 FPS"
python -m unittest discover -s tests -v
```

Optional [Windows diagnostics](tools/windows/README.md) include a read-only hardware inventory, a short performance capture and local numeric summaries, including a bounded Python launcher and optional event-time brackets. See [live workload monitoring](docs/LIVE_MONITORING.md) to play or work normally during an authorized capture. They use built-in CIM providers and Python's standard library when a summary is needed. Inspect the scripts and authorize each capture on the target device; do not elevate or change settings merely to collect telemetry. Hosted Windows CI checks collection and format, but physical hardware and ordinary-user execution require separate testing.

The optional Windows setting adapter can read mouse pointer speed, prepare a manual reversible change and compare the resulting value. See [Windows diagnostics](tools/windows/README.md). It cannot write settings. The optional [manual recovery reference](docs/SUPERVISED.md#phase-6b-persistent-recovery-reference-for-a-real-manual-change) stores a reviewed original value before a user-performed pointer-speed change and classifies subsequent observations without replay or automatic rollback. The optional startup review helper inventories a limited set of Run registrations and organizes user-confirmed startup/background/close preferences into manual change candidates with rollback values.

Developer-only [supervised action simulators](docs/SUPERVISED.md) exercise approval, expiry, state checks, rollback and persistent recovery on synthetic preferences. The optional SQLite prototype separates proposal data from terminal review. Neither simulator can change Windows settings or enforce an independent authorization boundary for an AI agent.

The optional [frame comparison helper](docs/FRAME_COMPARISON.md) analyzes normalized, repeated local graphics trials with hard constraints and an observed Pareto frontier across FPS, frame-time p95 and optional user-rated quality. Existing compatible PresentMon console CSVs can be imported and compared locally without installing PresentMon or preparing interval arrays manually. It does not collect frames, tune applications or change settings.

The optional [workload comparison helper](docs/WORKLOAD_COMPARISON.md) compares repeated, correctly completed application workloads by execution time, productivity, measured energy, peak memory and output quality. It shares the Pareto analysis and explicit baseline comparison with the graphics comparator, without launching applications or collecting telemetry. Both distinguish directional median changes from overlapping observed ranges; neither establishes causation or automatically keeps or reverses a setting.

The optional [local preference profiles](docs/PROFILES.md) preserve user-reviewed goals and constraints across applications, devices and AI sessions in a private JSON file. They resolve scope conflicts and retain the strictest applicable limits, without granting execution authority or automatically storing data.

The [assistant capability preflight](docs/CAPABILITIES.md) covers ChatGPT, Claude, Codex, Claude Code and other assistants. Its optional deterministic evaluator distinguishes trusted instruction access, actual target, supported read tools, bounded collection, output handling and requested mode. It never grants execution permission.

The optional [assistant read bridge](docs/ASSISTANT_BRIDGE.md) gives any chat assistant a small fixed JSON request protocol for operator-run Windows, Linux/SteamOS and macOS inventory and baseline monitoring, plus Windows pointer speed. The user collects and reviews locally, then chooses whether to share a result. It is not a live client connector or a permission broker.

The optional [proposer isolation laboratory](docs/ISOLATION.md) provides a disconnected native Windows Sandbox profile and a strict external proposal import into the manual recovery workflow. It requires separate host/guest acceptance before any claim of effective isolation. No sandbox installation or enabled writer is included.

The optional [Linux and SteamOS diagnostic baseline](knowledge/guides/linux_steamos.md) collects minimal CPU and memory information from the calling Linux environment using the standard library. The optional short monitor adds aggregate CPU activity, memory pressure and explicitly selected thermal-zone/battery readings with compact local summaries. The guide supports manual preference transfer to SteamOS and reuse of the offline comparators. Hosted Linux CI is not physical Steam Deck acceptance; supervised Linux reads and automatic writes remain unsupported.

The optional [macOS diagnostic baseline](knowledge/guides/macos.md) reads CPU counts, memory capacity, architecture and current-process Rosetta status with an opt-in battery snapshot. The short monitor adds aggregate CPU activity, free/wired/compressor memory page statistics and optional battery summaries. Native macOS CI covers Intel and Apple silicon environments; physical devices, translated Python and actual battery acceptance require further validation. No supervised macOS reads or automatic writes are enabled.

## Repository map

`AGENTS.md` is the authoritative router. `info_for_ai/` contains indexed workflow instructions, `knowledge/` contains reusable reference guides and source records, `docs/` describes usage and development, `gnome_deck/` contains the deterministic route validator, `tools/` contains optional local helpers, and `tests/` contains regression tests. User profiles and raw diagnostics are not public repository content.

The project is inspired by the indexed architecture of [Knotbase](https://github.com/DOKOS-TAYOS/knotbase). No third-party binaries or source modules are bundled. Third-party products retain their own licenses.

## Remote servers and virtual machines (pilot)

Keep Gnome Deck, the assistant and Python on the controller; use an existing approved SSH, remote desktop or VM console on the destination. The optional fixed Linux SSH snapshot needs no Gnome Deck installation or Python on the target. Try a non-networking plan from the trusted checkout:

```text
python -m gnome_deck.remote_read --host vm.example.org --user operator --profile vpn_knock_spa_ssh
```

For actual authorized reads, follow [remote access](docs/REMOTE_ACCESS.md) to verify host identity, prepare the existing connection and review the exact command. Use the controller's trusted Python 3.10+ interpreter. Select the exact administrator-approved profile for real SSH reads: plain SSH on the approved network, port knocking, SPA, VPN or their combinations. The helper requires ordered local confirmations before a single SSH attempt; native access clients and secrets stay under operator control, and firewall enforcement is external. No profile is silently substituted on failure. RDP/VM console and other SSH workflows remain operator-controlled by default; there is no generic remote writer or automatic reboot executor. Game configuration closes task-launched games after verification unless the game was open initially, the user requests it stay open, or closure is unsafe. Updates and performance comparisons explicitly assess restart requirements and verify the resulting effective state.
