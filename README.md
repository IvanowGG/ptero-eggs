<div align="center">

# 🍳 ptero-eggs

**Validated PTDL_v2 eggs for Pterodactyl and Pelican: Paper, Velocity, Node.js, Python, Discord bots and static sites. Import, fill in your info, start.**

[![CI](https://github.com/IvanowGG/ptero-eggs/actions/workflows/ci.yml/badge.svg)](https://github.com/IvanowGG/ptero-eggs/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/IvanowGG/ptero-eggs)](https://github.com/IvanowGG/ptero-eggs/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Format](https://img.shields.io/badge/egg%20format-PTDL__v2-f5b942)
![Python](https://img.shields.io/badge/tooling-Python%203.10%2B-3776AB?logo=python&logoColor=white)

<img src="docs/screenshots/install-tests.png" alt="Every egg installed in its real installer container and booted" width="820">

</div>

## Features

- **6 eggs** in the panel's own export format (`PTDL_v2`), ready to import.
- **Built on [ptero-yolks](https://github.com/IvanowGG/ptero-yolks)**: small, non-root, multi-arch runtime images.
- **User-friendly variables** with validation rules: versions, memory flags, git URL, branch, tokens, start command, EULA. Ports come from the server's allocation (`{{server.build.default.port}}` / `SERVER_PORT`).
- **Safe installs**: Paper and Velocity jars are downloaded from the PaperMC Fill API and checked against their SHA-256; git installs support private repositories with a token.
- **Validator** ([`scripts/validate.py`](scripts/validate.py)) checks each egg against a [JSON Schema](schemas/egg-ptdl-v2.schema.json) plus checks that the schema can't express. It found a real bug while this repo was being built: `|` inside a `regex:` rule gets split by the panel.
- **Install scripts tested for real**: shellcheck, plus [`scripts/test_install.py`](scripts/test_install.py), which runs every installer in its real container and then boots the servers until they print their "done" line or serve HTTP 200.

## Quick start

1. Download an egg from [`eggs/`](eggs) or the [latest release](https://github.com/IvanowGG/ptero-eggs/releases/latest).
2. Panel: **Admin → Nests → Import Egg**, choose the file and a nest.
3. Create a server with the egg, set the variables (version, EULA, git URL, token...) and start it.

## Eggs

| Egg | Images | Install container | Key variables |
|-----|--------|-------------------|---------------|
| [Paper](eggs/paper/egg-paper.json) | `java_25`, `java_21` | `installers:alpine` | `MINECRAFT_VERSION`, `BUILD_NUMBER`, `SERVER_JARFILE`, `EULA`, `JVM_FLAGS` |
| [Velocity](eggs/velocity/egg-velocity.json) | `java_25`, `java_21` | `installers:alpine` | `VELOCITY_VERSION`, `SERVER_JARFILE` |
| [Node.js App](eggs/nodejs-app/egg-nodejs-app.json) | `nodejs_24`, `nodejs_22` | `node:22-trixie-slim` | `GIT_ADDRESS`, `BRANCH`, `USERNAME`, `ACCESS_TOKEN`, `AUTO_UPDATE`, `NODE_PACKAGES`, `START_COMMAND` |
| [Python App](eggs/python-app/egg-python-app.json) | `python_3.13` | `python:3.13-slim-trixie` | git variables, `PY_PACKAGES`, `REQUIREMENTS_FILE`, `PY_FILE` |
| [Discord Bot](eggs/discord-bot/egg-discord-bot.json) | `nodejs_24`, `nodejs_22`, `python_3.13` | `installers:debian` | `BOT_LANGUAGE`, `DISCORD_TOKEN`, `MAIN_FILE`, git variables |
| [Static Website (Caddy)](eggs/caddy-static/egg-caddy-static.json) | `debian` | `installers:alpine` | `CADDY_VERSION`, `GIT_ADDRESS`, `BRANCH` |

### Paper

Installs any Minecraft version (`latest` picks the newest stable release, skipping pre-releases) and any build number, verifies the jar, creates `server.properties` and writes `eula.txt` only when `EULA` is `true`. Memory uses `-XX:MaxRAMPercentage=95.0`, so the panel's memory limit is the only knob; extra flags go in `JVM_FLAGS`. The panel rewrites `server-ip`, `server-port` and `query.port` from the allocation on every start.

### Velocity

Installs a stable Velocity build (or a pinned `x.y.z`), writes a minimal `velocity.toml` with modern forwarding and generates a random `forwarding.secret` to paste into your Paper servers' `paper-global.yml`. The `bind` line follows the allocation. Velocity 4.x is compiled for Java 25, so `java_25` is the default image; choose `java_21` only when pinning a 3.x version.

### Node.js App

Clones your repository (public, or private with `USERNAME` + `ACCESS_TOKEN`), runs `npm ci`/`npm install --omit=dev`, optionally `git pull` on each start (`AUTO_UPDATE=1`), installs extra `NODE_PACKAGES` and runs `START_COMMAND` (default `npm start`). With no repository it creates a tiny HTTP app that listens on `SERVER_PORT`, so the server works immediately.

### Python App

Same git flow; requirements are installed into the server volume's user site (`/home/container/.local`) so they survive restarts. Default `PY_FILE` is a starter HTTP server on `SERVER_PORT`.

### Discord Bot

Choose `BOT_LANGUAGE=node` (discord.js) or `python` (discord.py) and the matching image. Paste the token into `DISCORD_TOKEN` (validated by format). With no repository you get a starter bot with a `/ping` slash command; the panel marks the server online when the bot logs `Logged in as`.

### Static Website (Caddy)

Downloads Caddy for the node's CPU (amd64/arm64), writes a `Caddyfile` that listens on `{$SERVER_PORT}` with zstd/gzip and access logs, and either clones your site into `public/` or creates a starter page. Upload files in the panel's file manager.

## Installation

| Way | How |
|-----|-----|
| Single egg | Download `eggs/<egg>/egg-<egg>.json` and import it in the panel |
| All eggs | Download `ptero-eggs-vX.Y.Z.zip` from the release |
| Your own images | `python scripts/sync.py --owner <github-user>` points every egg at `ghcr.io/<github-user>/ptero-yolks` |

> The eggs in this repository reference `ghcr.io/ivanowgg/ptero-yolks`. Release assets have the owner filled in by the release workflow.

## Usage: validating eggs

```console
$ python scripts/validate.py
[ OK ] eggs/caddy-static/egg-caddy-static.json
[ OK ] eggs/discord-bot/egg-discord-bot.json
       warning DISCORD_TOKEN: default is empty but the variable is required; users must fill it in
[ OK ] eggs/nodejs-app/egg-nodejs-app.json
[ OK ] eggs/paper/egg-paper.json
[ OK ] eggs/python-app/egg-python-app.json
[ OK ] eggs/velocity/egg-velocity.json

6/6 eggs valid
```

It works on any egg, including ones from other repositories: `python scripts/validate.py path/to/egg-foo.json`. `--strict` turns warnings into failures.

What it checks:

| Check | Example error |
|-------|---------------|
| JSON Schema (structure, types, `PTDL_v2`, reserved env names) | `schema: meta/version: 'PTDL_v2' was expected` |
| `config.files` / `startup` / `logs` are JSON objects inside strings | `config.files is not valid JSON` |
| File parsers are ones Wings supports | `config.files[server.properties]: parser must be one of ...` |
| Startup placeholders are defined | `startup uses {{NOT_DEFINED}} but no variable NOT_DEFINED is defined` |
| Rules are known Laravel rules, regexes compile, no `\|` inside a regex | `unknown validation rule '[0-9]+)$/' (a '\|' inside a regex splits the rule ...)` |
| Defaults satisfy their own rules | `EULA: default value 'maybe' is not one of true,false` |
| Embedded install script matches `install.sh` | `embedded install script differs from install.sh; run scripts/sync.py` |

![validator](docs/screenshots/validate.png)

## Configuration

| Script | Option | Purpose |
|--------|--------|---------|
| `scripts/validate.py` | `[EGG ...]`, `--strict` | Validate eggs (default: all in `eggs/`) |
| `scripts/sync.py` | `--check`, `--owner NAME` | Embed `install.sh` into eggs; set the image owner |
| `scripts/test_install.py` | `[EGG ...]`, env `YOLK_IMAGE_PREFIX` | Run installers and boot servers in Docker |

## Screenshots

| Install + boot tests | Validator | Architecture |
|---|---|---|
| ![install](docs/screenshots/install-tests.png) | ![validate](docs/screenshots/validate.png) | ![architecture](docs/screenshots/architecture.png) |

## Architecture

![How ptero-yolks and ptero-eggs fit together](docs/screenshots/architecture.png)

```text
eggs/<egg>/install.sh        install script (source of truth, shellchecked)
eggs/<egg>/egg-<egg>.json    importable egg; script embedded by scripts/sync.py
schemas/egg-ptdl-v2.schema.json
scripts/validate.py          schema + semantic validation
scripts/sync.py              embed scripts, rewrite image owner
scripts/test_install.py      real install + boot tests in Docker
tests/                       pytest suite for the tooling
docs/diagram.html            source of the architecture diagram
```

## Development and tests

```bash
pip install -r requirements-dev.txt
python scripts/validate.py              # validate all eggs
pytest -q                               # 48 unit tests
ruff check scripts tests
shellcheck eggs/*/install.sh
python scripts/test_install.py          # needs Docker + network
```

After editing an `install.sh`, run `python scripts/sync.py` so the egg JSON embeds the new script (CI fails otherwise).

## Roadmap

- Fabric and Purpur eggs
- Pelican-specific export format alongside PTDL_v2
- Paper plugin auto-install variable (Modrinth project IDs)

## License

[MIT](LICENSE) © 2026 Ivailo Ivanov
