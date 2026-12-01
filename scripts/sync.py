#!/usr/bin/env python3
"""Keep egg JSON files in sync with their install scripts.

python scripts/sync.py                 embed eggs/<egg>/install.sh into each egg
python scripts/sync.py --check         exit 1 if any egg is out of date (CI)
python scripts/sync.py --owner myname  point docker_images at ghcr.io/myname/ptero-yolks
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IMAGE_RE = re.compile(r"^ghcr\.io/[^/]+/ptero-yolks:")


def sync_egg(path: Path, owner: str | None) -> tuple[str, str]:
    """Return (old_text, new_text) for one egg file."""
    old = path.read_text(encoding="utf-8")
    egg = json.loads(old)
    script = path.parent / "install.sh"
    if script.exists():
        egg["scripts"]["installation"]["script"] = script.read_text(encoding="utf-8").replace("\r\n", "\n")
    if owner:
        egg["docker_images"] = {
            label: IMAGE_RE.sub(f"ghcr.io/{owner.lower()}/ptero-yolks:", image) for label, image in egg["docker_images"].items()
        }
    new = json.dumps(egg, indent=4, ensure_ascii=False) + "\n"
    return old.replace("\r\n", "\n"), new


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Embed install scripts into eggs.")
    parser.add_argument("--check", action="store_true", help="only report eggs that are out of date")
    parser.add_argument("--owner", help="GitHub owner hosting the ptero-yolks images")
    args = parser.parse_args(argv)

    stale = 0
    for path in sorted(ROOT.glob("eggs/*/egg-*.json")):
        old, new = sync_egg(path, args.owner)
        if old == new:
            continue
        stale += 1
        rel = path.relative_to(ROOT).as_posix()
        if args.check:
            print(f"out of date: {rel}")
        else:
            path.write_text(new, encoding="utf-8", newline="\n")
            print(f"updated: {rel}")
    if args.check and stale:
        print("run: python scripts/sync.py", file=sys.stderr)
        return 1
    if not stale:
        print("all eggs up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
