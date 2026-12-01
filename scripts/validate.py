#!/usr/bin/env python3
"""Validate Pterodactyl PTDL_v2 eggs.

Checks every egg against schemas/egg-ptdl-v2.schema.json and then runs
semantic checks the panel would only fail on at import or boot time:

* config.files / config.startup / config.logs are JSON objects encoded in strings
* config file parsers are ones Wings supports, startup "done" is set
* every {{VAR}} in the startup command is an egg variable or a Wings built-in
* env_variable names are unique
* validation rules are known Laravel rules, regexes compile, and the panel's
  "|" rule separator is not hidden inside a regex
* default values satisfy their own rules
* the embedded install script matches eggs/<egg>/install.sh

Usage: python scripts/validate.py [EGG_JSON ...]   (default: eggs/*/egg-*.json)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = ROOT / "schemas" / "egg-ptdl-v2.schema.json"

# Environment variables Wings always provides to the server container.
BUILTIN_VARS = {"SERVER_MEMORY", "SERVER_IP", "SERVER_PORT", "TZ", "P_SERVER_LOCATION", "P_SERVER_UUID", "P_SERVER_ALLOCATION_LIMIT"}
WINGS_PARSERS = {"file", "yaml", "properties", "ini", "json", "xml"}

# Laravel validation rules (names only). Rules in EVALUATED are also checked
# against default values; the others are accepted without evaluation.
EVALUATED = {
    "required",
    "nullable",
    "string",
    "integer",
    "numeric",
    "boolean",
    "in",
    "not_in",
    "regex",
    "not_regex",
    "max",
    "min",
    "between",
    "size",
    "url",
    "alpha",
    "alpha_dash",
    "alpha_num",
}
KNOWN_RULES = EVALUATED | {
    "sometimes",
    "present",
    "filled",
    "array",
    "ip",
    "ipv4",
    "ipv6",
    "email",
    "json",
    "digits",
    "digits_between",
    "starts_with",
    "ends_with",
    "uuid",
    "lowercase",
    "uppercase",
    "accepted",
    "declined",
    "date",
    "timezone",
    "active_url",
    "gt",
    "gte",
    "lt",
    "lte",
    "different",
    "same",
}

PLACEHOLDER = re.compile(r"\{\{\s*([A-Za-z0-9_.]+)\s*\}\}")
GREEN, RED, YELLOW, BOLD, DIM, RESET = "\033[32m", "\033[31m", "\033[33m", "\033[1m", "\033[2m", "\033[0m"


@dataclass
class Report:
    path: Path
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def split_rules(rules: str) -> list[tuple[str, str | None]]:
    """Split a rule string the way the panel does (on every "|")."""
    out = []
    for part in rules.split("|"):
        name, _, arg = part.partition(":")
        out.append((name.strip(), arg if _ else None))
    return out


def php_regex(pattern: str) -> re.Pattern[str]:
    """Convert a PHP/PCRE delimited regex like /^a+$/i into a Python pattern."""
    if len(pattern) < 2:
        raise ValueError("empty regex")
    delim = pattern[0]
    end = pattern.rfind(delim)
    if end <= 0:
        raise ValueError(f"regex {pattern!r} has no closing delimiter {delim!r}")
    body, flags = pattern[1:end], pattern[end + 1 :]
    pyflags = 0
    for f in flags:
        if f == "i":
            pyflags |= re.IGNORECASE
        elif f == "m":
            pyflags |= re.MULTILINE
        elif f == "s":
            pyflags |= re.DOTALL
        elif f == "u":
            pass
        else:
            raise ValueError(f"unsupported regex flag {f!r}")
    return re.compile(body, pyflags)


def _is_number(value: str) -> bool:
    try:
        float(value)
    except ValueError:
        return False
    return True


def check_value(value: str, rules: list[tuple[str, str | None]]) -> list[str]:
    """Return the rule violations of `value` (Laravel semantics, simplified)."""
    names = {name for name, _ in rules}
    if value == "":
        return ["is empty but the variable is required"] if "required" in names else []
    numeric = bool(names & {"integer", "numeric"})
    problems = []
    for name, arg in rules:
        if name == "integer" and not re.fullmatch(r"-?\d+", value):
            problems.append("is not an integer")
        elif name == "numeric" and not _is_number(value):
            problems.append("is not numeric")
        elif name == "boolean" and value not in {"true", "false", "1", "0"}:
            problems.append("is not a boolean (true/false/1/0)")
        elif name == "in" and value not in (arg or "").split(","):
            problems.append(f"is not one of {arg}")
        elif name == "not_in" and value in (arg or "").split(","):
            problems.append(f"is one of the forbidden values {arg}")
        elif name == "regex" and not php_regex(arg or "").search(value):
            problems.append(f"does not match {arg}")
        elif name == "not_regex" and php_regex(arg or "").search(value):
            problems.append(f"matches the forbidden pattern {arg}")
        elif name in {"max", "min", "size", "between"}:
            size = float(value) if numeric and _is_number(value) else len(value)
            bounds = [float(x) for x in (arg or "").split(",")]
            if name == "max" and size > bounds[0]:
                problems.append(f"is larger than max:{arg}")
            elif name == "min" and size < bounds[0]:
                problems.append(f"is smaller than min:{arg}")
            elif name == "size" and size != bounds[0]:
                problems.append(f"does not have size {arg}")
            elif name == "between" and not bounds[0] <= size <= bounds[1]:
                problems.append(f"is not between {arg}")
        elif name == "url":
            parsed = urlparse(value)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                problems.append("is not a valid URL")
        elif name == "alpha" and not value.isalpha():
            problems.append("is not alphabetic")
        elif name == "alpha_num" and not value.isalnum():
            problems.append("is not alphanumeric")
        elif name == "alpha_dash" and not re.fullmatch(r"[A-Za-z0-9_-]+", value):
            problems.append("contains characters other than letters, numbers, - and _")
    return problems


def check_rules(env: str, rules_str: str, report: Report) -> list[tuple[str, str | None]] | None:
    rules = split_rules(rules_str)
    ok = True
    for name, arg in rules:
        if name not in KNOWN_RULES:
            hint = (
                " (a '|' inside a regex splits the rule; the panel separates rules on '|')"
                if any(n in {"regex", "not_regex"} for n, _ in rules)
                else ""
            )
            report.errors.append(f"{env}: unknown validation rule {name!r}{hint}")
            ok = False
        elif name in {"regex", "not_regex"}:
            try:
                php_regex(arg or "")
            except (ValueError, re.error) as exc:
                report.errors.append(f"{env}: invalid {name} {arg!r}: {exc}")
                ok = False
        elif name in {"in", "not_in", "max", "min", "between", "size"} and not arg:
            report.errors.append(f"{env}: rule {name!r} needs an argument")
            ok = False
        elif name in {"max", "min", "size", "between"}:
            parts = (arg or "").split(",")
            if not all(_is_number(p) for p in parts) or (name == "between") != (len(parts) == 2):
                report.errors.append(f"{env}: rule {name}:{arg} has invalid bounds")
                ok = False
    names = [n for n, _ in rules]
    if "required" in names and "nullable" in names:
        report.errors.append(f"{env}: rules contain both required and nullable")
        ok = False
    return rules if ok else None


def parse_json_string(value: str, what: str, report: Report) -> object | None:
    try:
        return json.loads(value)
    except json.JSONDecodeError as exc:
        report.errors.append(f"{what} is not valid JSON: {exc.msg} (line {exc.lineno})")
        return None


def validate_egg(path: Path, validator: Draft202012Validator) -> Report:
    report = Report(path)
    try:
        egg = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        report.errors.append(f"cannot read JSON: {exc}")
        return report

    for err in sorted(validator.iter_errors(egg), key=lambda e: list(e.absolute_path)):
        where = "/".join(str(p) for p in err.absolute_path) or "(root)"
        report.errors.append(f"schema: {where}: {err.message}")
    if report.errors:
        return report  # semantic checks assume the basic shape is right

    config = egg["config"]
    files = parse_json_string(config["files"], "config.files", report)
    if files is not None:
        if not isinstance(files, dict):
            report.errors.append("config.files must be a JSON object")
        else:
            for name, spec in files.items():
                if not isinstance(spec, dict) or spec.get("parser") not in WINGS_PARSERS:
                    report.errors.append(f"config.files[{name}]: parser must be one of {sorted(WINGS_PARSERS)}")
                elif not isinstance(spec.get("find"), dict) or not spec["find"]:
                    report.errors.append(f"config.files[{name}]: 'find' must be a non-empty object")

    startup_cfg = parse_json_string(config["startup"], "config.startup", report)
    if startup_cfg is not None:
        done = startup_cfg.get("done") if isinstance(startup_cfg, dict) else None
        if isinstance(done, str):
            done = [done]
        if not done or not all(isinstance(d, str) and d for d in done):
            report.errors.append("config.startup.done must be a non-empty string or list of strings")
    logs = parse_json_string(config["logs"], "config.logs", report)
    if logs is not None and not isinstance(logs, dict):
        report.errors.append("config.logs must be a JSON object")

    variables = egg["variables"]
    envs = [v["env_variable"] for v in variables]
    for dup in sorted({e for e in envs if envs.count(e) > 1}):
        report.errors.append(f"env_variable {dup} is defined more than once")

    for var in variables:
        env = var["env_variable"]
        rules = check_rules(env, var["rules"], report)
        if rules is None:
            continue
        default = var["default_value"] or ""
        for problem in check_value(default, rules):
            if default == "" and var["user_editable"]:
                report.warnings.append(f"{env}: default {problem}; users must fill it in")
            else:
                report.errors.append(f"{env}: default value {default!r} {problem}")

    known = set(envs) | BUILTIN_VARS
    for name in PLACEHOLDER.findall(egg["startup"]):
        if name not in known:
            report.errors.append(f"startup uses {{{{{name}}}}} but no variable {name} is defined")

    script = egg["scripts"]["installation"]["script"]
    used = egg["startup"] + script
    for env in envs:
        if env not in used:
            report.warnings.append(f"{env} is not used by the startup command or install script")

    if "\r\n" in script:
        report.errors.append("install script has CRLF line endings")
    source = path.parent / "install.sh"
    if source.exists() and source.read_text(encoding="utf-8").replace("\r\n", "\n") != script:
        report.errors.append(f"embedded install script differs from {source.name}; run scripts/sync.py")

    for label, image in egg["docker_images"].items():
        if image.endswith(":latest"):
            report.warnings.append(f"docker image {label!r} uses the moving :latest tag")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("eggs", nargs="*", type=Path, help="egg JSON files (default: eggs/*/egg-*.json)")
    parser.add_argument("--strict", action="store_true", help="treat warnings as errors")
    args = parser.parse_args(argv)

    paths = args.eggs or sorted(ROOT.glob("eggs/*/egg-*.json"))
    if not paths:
        print("no eggs found", file=sys.stderr)
        return 2
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=FormatChecker())

    failed = 0
    for path in paths:
        report = validate_egg(path, validator)
        bad = not report.ok or (args.strict and report.warnings)
        failed += bool(bad)
        mark = f"{RED}FAIL{RESET}" if bad else f"{GREEN} OK {RESET}"
        try:
            shown = path.resolve().relative_to(ROOT)
        except ValueError:
            shown = path
        print(f"[{mark}] {BOLD}{shown.as_posix()}{RESET}")
        for err in report.errors:
            print(f"       {RED}error{RESET}   {err}")
        for warn in report.warnings:
            print(f"       {YELLOW}warning{RESET} {DIM}{warn}{RESET}")
    total = len(paths)
    color = RED if failed else GREEN
    print(f"\n{color}{BOLD}{total - failed}/{total} eggs valid{RESET}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
