# Gnome Deck

A Windows-first, provider-independent AI instruction library for configuring, diagnosing, maintaining and optimizing computers and applications. MIT-licensed project code and documentation; no AI service, subscription, GitHub account or installed third-party tool is required for public-reference use.

**Status: initial development snapshot, not an installed or validated autonomous agent.** The canonical repository is [DOKOS-TAYOS/gnomo_dec](https://github.com/DOKOS-TAYOS/gnomo_dec). It is private at the time of integration; public-reference access without a GitHub account is a planned deployment mode, not currently available. This snapshot does not contain an installer, a privilege broker, an automatic optimizer or a supported mutation runtime.

## Start here

- **Chat only:** use [PUBLIC_PROJECT_INSTRUCTIONS.md](PUBLIC_PROJECT_INSTRUCTIONS.md) with the verified public repository URL once available, or supply this snapshot's `AGENTS.md` and the selected files manually. The assistant reads only the needed instructions. You perform any device changes yourself.
- **Local agent:** download or clone the verified repository only when local tools are useful. Follow [BOOTSTRAP.md](BOOTSTRAP.md). No fork or account is required for a public clone. Do not grant blanket administrator rights.
- **Learn or customize:** read [docs/USER_GUIDE.md](docs/USER_GUIDE.md), [docs/SPECIFICATION.md](docs/SPECIFICATION.md), and [docs/MAINTENANCE.md](docs/MAINTENANCE.md).

## Examples

`#HELP` lists available instruction routes. `#SETUP Configure my new Windows PC for work and games`. `#DIAG My PC becomes slow when gaming`. `#OPTIMIZE Warframe for stable frame times while keeping good graphics`. `#TRANSFER desktop; Steam Deck; Warframe`. `#SOFTWARE PresentMon` investigates a software choice before installation. Natural language works too.

These are assistant instruction routes, not executable OS commands. They do not grant permission to access or change a device.

## Local development (optional)

Python 3.10+ and its standard library are enough to validate the instruction package and resolve compact routes; no pip install is needed. The chat mode does not require Python.

```sh
python -m gnome_deck validate
python -m gnome_deck route "#OPTIMIZE Warframe at 60 FPS"
python -m unittest discover -s tests -v
```

A preliminary Windows-only inventory script is provided in `tools/windows/inventory.ps1`. It queries local CIM classes, emits a privacy-minimized JSON snapshot and does not change settings or install software. It needs Windows testing before being described as supported. Inspect its source and run it without elevation if you explicitly authorize collection. The optional helper and validator are independent of any AI provider.

## Repository map

`AGENTS.md` is the authoritative router. `info_for_ai/` contains indexed workflow instructions, `knowledge/` contains reusable reference guides and source records, `docs/` describes usage and development, `gnome_deck/` contains the deterministic route validator, `tools/` contains optional local helpers, and `tests/` contains regression tests. User profiles and raw diagnostics are not public repository content.

The project is inspired by the indexed architecture of [Knotbase](https://github.com/DOKOS-TAYOS/knotbase). No third-party binaries or source modules are bundled. Third-party products retain their own licenses.
