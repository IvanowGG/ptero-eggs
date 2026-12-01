# Contributing

Thanks for helping out!

## Adding or changing an egg

1. Create `eggs/<slug>/install.sh` and `eggs/<slug>/egg-<slug>.json` (copy an existing egg as a template).
2. Edit the install script, then run `python scripts/sync.py` to embed it into the egg JSON.
3. Use ptero-yolks images (`ghcr.io/ivanowgg/ptero-yolks:<tag>`).
4. Keep validation rules free of `|` inside `regex:` (the panel splits rules on `|`); combine `regex` and `not_regex` instead.
5. Add a case to `CASES` in `scripts/test_install.py` listing the files the installer must create.

## Checks

```bash
pip install -r requirements-dev.txt
python scripts/validate.py --strict
python scripts/sync.py --check
pytest -q
ruff check scripts tests && ruff format --check scripts tests
shellcheck eggs/*/install.sh
python scripts/test_install.py <slug>   # Docker + network
```

## Commits

Use [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `ci:` ...).
