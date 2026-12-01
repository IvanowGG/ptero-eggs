#!/usr/bin/env python3
"""Run egg install scripts for real, the way Wings does, then boot some servers.

For every egg: start the egg's install container with its default variables,
mount an empty directory at /mnt/server, run the embedded script with the
egg's entrypoint and check the files it should produce. For web eggs, start
the installed server in its ptero-yolks image with the egg's STARTUP command
and fetch a page over HTTP.

  python scripts/test_install.py                 all eggs
  python scripts/test_install.py paper caddy-static
  YOLK_IMAGE_PREFIX=ptero-yolks python scripts/test_install.py   use locally built yolks

Needs Docker and network access.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / ".install-test"
GREEN, RED, BOLD, DIM, RESET = "\033[32m", "\033[31m", "\033[1m", "\033[2m", "\033[0m"


@dataclass
class Case:
    egg: str
    name: str
    expect: list[str]
    env: dict[str, str] = field(default_factory=dict)
    serve: str | None = None  # text expected from http://127.0.0.1:<port>/ after starting
    boot: bool = False  # start the server and wait for the egg's "done" console line


CASES = [
    Case("paper", "paper", ["server.jar", "server.properties", "eula.txt"], {"EULA": "true"}, boot=True),
    Case("velocity", "velocity", ["velocity.jar", "velocity.toml", "forwarding.secret"], boot=True),
    Case("nodejs-app", "nodejs-app", ["package.json", "index.js", "package-lock.json"], serve="Hello from Pterodactyl"),
    Case("python-app", "python-app", ["app.py"], serve="Directory listing"),
    Case("discord-bot", "discord-bot (node)", ["package.json", "bot.js"]),
    Case("discord-bot", "discord-bot (python)", ["bot.py", "requirements.txt"], {"BOT_LANGUAGE": "python"}),
    Case("caddy-static", "caddy-static", ["caddy", "Caddyfile", "public/index.html"], serve="Your site is live"),
]


def load_egg(slug: str) -> dict:
    return json.loads((ROOT / "eggs" / slug / f"egg-{slug}.json").read_text(encoding="utf-8"))


def docker(*args: str, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


def variables(egg: dict, overrides: dict[str, str]) -> dict[str, str]:
    env = {v["env_variable"]: v["default_value"] or "" for v in egg["variables"]}
    env.update(overrides)
    return env


def env_args(env: dict[str, str]) -> list[str]:
    out = []
    for key, value in env.items():
        out += ["-e", f"{key}={value}"]
    return out


def run_install(case: Case, egg: dict, server_dir: Path) -> tuple[bool, str]:
    inst = egg["scripts"]["installation"]
    script = server_dir.parent / f"{server_dir.name}-install.sh"
    script.write_text(inst["script"], encoding="utf-8", newline="\n")
    env = variables(egg, case.env) | {"SERVER_PORT": "25565", "SERVER_MEMORY": "1024"}
    proc = docker(
        "run", "--rm",
        "-v", f"{server_dir}:/mnt/server",
        "-v", f"{script}:/mnt/install/install.sh:ro",
        *env_args(env),
        "--entrypoint", inst["entrypoint"],
        inst["container"], "/mnt/install/install.sh",
        timeout=900,
    )  # fmt: skip
    return proc.returncode == 0, (proc.stdout + proc.stderr)


def done_lines(egg: dict) -> list[str]:
    done = json.loads(egg["config"]["startup"])["done"]
    return [done] if isinstance(done, str) else done


def serve_check(case: Case, egg: dict, server_dir: Path, port: int) -> tuple[bool, str]:
    image = next(iter(egg["docker_images"].values()))
    prefix = os.environ.get("YOLK_IMAGE_PREFIX")
    if prefix:
        image = f"{prefix}:{image.rsplit(':', 1)[1]}"
    env = variables(egg, case.env) | {"SERVER_PORT": str(port), "SERVER_MEMORY": "1536", "STARTUP": egg["startup"]}
    name = f"egg-test-{case.egg}-{os.getpid()}"
    docker("rm", "-f", name)
    # Wings always sets a memory limit; Java's MaxRAMPercentage relies on it.
    proc = docker(
        "run", "-d", "--name", name, "--memory", "1536m",
        "-p", f"{port}:{port}", "-v", f"{server_dir}:/home/container",
        *env_args(env), image,
    )  # fmt: skip
    if proc.returncode != 0:
        return False, proc.stderr
    try:
        deadline = time.time() + 240
        while time.time() < deadline:
            state = docker("inspect", "-f", "{{.State.Running}}", name).stdout.strip()
            if state != "true":
                logs = docker("logs", name)
                return False, "container exited:\n" + (logs.stdout + logs.stderr)[-1500:]
            if case.boot:
                logs = docker("logs", name)
                text = logs.stdout + logs.stderr
                hit = next((d for d in done_lines(egg) if d in text), None)
                if hit:
                    line = next(ln for ln in text.splitlines() if hit in ln)
                    return True, f"console reached done line: {line.strip()[-90:]}"
                time.sleep(2)
                continue
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=3) as resp:
                    body = resp.read().decode("utf-8", "replace")
                if case.serve and case.serve in body:
                    return True, f"HTTP {resp.status} on :{port}, page contains {case.serve!r}"
            except OSError:
                pass
            time.sleep(1)
        return False, docker("logs", name).stdout[-2000:]
    finally:
        docker("rm", "-f", name)


def main(argv: list[str]) -> int:
    selected = [c for c in CASES if not argv or c.egg in argv]
    if WORK.exists():
        shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir()
    failed = 0
    for index, case in enumerate(selected):
        egg = load_egg(case.egg)
        server_dir = WORK / case.name.replace(" ", "_").replace("(", "").replace(")", "")
        server_dir.mkdir()
        print(f"{BOLD}==> {case.name}{RESET} {DIM}({egg['scripts']['installation']['container']}){RESET}")
        started = time.time()
        ok, log = run_install(case, egg, server_dir)
        tail = [line for line in log.strip().splitlines() if line.strip()][-3:]
        for line in tail:
            print(f"  {DIM}| {line[:110]}{RESET}")
        missing = [f for f in case.expect if not (server_dir / f).exists()]
        if not ok or missing:
            print(f"  {RED}FAIL install (exit ok={ok}, missing={missing}){RESET}")
            failed += 1
            continue
        print(f"  {GREEN}install ok{RESET} in {time.time() - started:.0f}s: {', '.join(case.expect)}")
        if case.serve or case.boot:
            ok, detail = serve_check(case, egg, server_dir, 18080 + index)
            if ok:
                print(f"  {GREEN}server ok{RESET}: {detail}")
            else:
                print(f"  {RED}FAIL server{RESET}: {detail}")
                failed += 1
    total = len(selected)
    print(f"\n{(RED if failed else GREEN)}{BOLD}{total - failed}/{total} install tests passed{RESET}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
