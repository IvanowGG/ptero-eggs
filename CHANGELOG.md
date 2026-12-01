# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.0.0] - 2026-12-01

### Added
- PTDL_v2 eggs: Paper, Velocity, Node.js App, Python App, Discord Bot (Node.js or Python), Static Website (Caddy), all using ptero-yolks images.
- Install scripts as separate, shellchecked files, embedded into the eggs by `scripts/sync.py` (`--owner` rewrites the image registry owner).
- JSON Schema for PTDL_v2 eggs and `scripts/validate.py` with semantic checks (config JSON, Wings parsers, placeholders, Laravel rules, regexes, defaults, script sync).
- `scripts/test_install.py`: runs every installer in its real container, then boots Paper and Velocity until their "done" line and checks HTTP 200 for the Node.js, Python and Caddy eggs.
- CI (lint, validate, pytest, shellcheck, install tests) and a release workflow that publishes the eggs as assets.

### Fixed
- Velocity defaults to the Java 25 image: Velocity 4.x is compiled for Java 25 and fails on Java 21.
- Alpine-based installers hand files to uid 988 so the server can rewrite its own config (Velocity crashed with AccessDeniedException on velocity.toml).
- Version regex rules no longer contain `|`, which the panel treats as a rule separator.

[Unreleased]: https://github.com/IvanowGG/ptero-eggs/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/IvanowGG/ptero-eggs/releases/tag/v1.0.0
