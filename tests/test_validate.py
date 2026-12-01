"""Tests for scripts/validate.py and scripts/sync.py."""

from __future__ import annotations

import copy
import json
import shutil
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import sync
import validate

EGGS = sorted(ROOT.glob("eggs/*/egg-*.json"))


@pytest.fixture(scope="module")
def validator() -> Draft202012Validator:
    schema = json.loads(validate.SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


@pytest.fixture
def paper(tmp_path: Path) -> tuple[Path, dict]:
    """A copy of the Paper egg (with its install.sh) in a temp dir."""
    src = ROOT / "eggs" / "paper"
    dst = tmp_path / "paper"
    shutil.copytree(src, dst)
    path = dst / "egg-paper.json"
    return path, json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, egg: dict) -> Path:
    path.write_text(json.dumps(egg, indent=4), encoding="utf-8")
    return path


def errors_for(path: Path, validator: Draft202012Validator) -> list[str]:
    return validate.validate_egg(path, validator).errors


def test_six_eggs_exist() -> None:
    assert {p.parent.name for p in EGGS} == {"paper", "velocity", "nodejs-app", "python-app", "discord-bot", "caddy-static"}


@pytest.mark.parametrize("path", EGGS, ids=lambda p: p.parent.name)
def test_repository_eggs_are_valid(path: Path, validator: Draft202012Validator) -> None:
    report = validate.validate_egg(path, validator)
    assert report.errors == []


@pytest.mark.parametrize("path", EGGS, ids=lambda p: p.parent.name)
def test_eggs_use_ptero_yolks_images(path: Path) -> None:
    egg = json.loads(path.read_text(encoding="utf-8"))
    assert all("/ptero-yolks:" in image for image in egg["docker_images"].values())


def test_missing_required_field(paper, validator) -> None:
    path, egg = paper
    del egg["startup"]
    assert any("'startup' is a required property" in e for e in errors_for(write(path, egg), validator))


def test_wrong_meta_version(paper, validator) -> None:
    path, egg = paper
    egg["meta"]["version"] = "PTDL_v1"
    assert any("meta/version" in e for e in errors_for(write(path, egg), validator))


def test_reserved_env_variable(paper, validator) -> None:
    path, egg = paper
    egg["variables"][0]["env_variable"] = "SERVER_PORT"
    assert any("env_variable" in e for e in errors_for(write(path, egg), validator))


def test_undefined_startup_placeholder(paper, validator) -> None:
    path, egg = paper
    egg["startup"] += " {{NOT_DEFINED}}"
    errors = errors_for(write(path, egg), validator)
    assert any("{{NOT_DEFINED}}" in e for e in errors)


def test_builtin_placeholders_are_allowed(paper, validator) -> None:
    path, egg = paper
    egg["startup"] += " --port {{SERVER_PORT}} --mem {{SERVER_MEMORY}}"
    assert errors_for(write(path, egg), validator) == []


def test_duplicate_env_variable(paper, validator) -> None:
    path, egg = paper
    egg["variables"].append(copy.deepcopy(egg["variables"][0]))
    assert any("more than once" in e for e in errors_for(write(path, egg), validator))


def test_pipe_inside_regex_is_rejected(paper, validator) -> None:
    path, egg = paper
    egg["variables"][0]["rules"] = "required|regex:/^(latest|[0-9.]+)$/"
    errors = errors_for(write(path, egg), validator)
    assert any("'|' inside a regex" in e for e in errors)


def test_unknown_rule(paper, validator) -> None:
    path, egg = paper
    egg["variables"][0]["rules"] = "required|strng"
    assert any("unknown validation rule 'strng'" in e for e in errors_for(write(path, egg), validator))


def test_default_must_satisfy_rules(paper, validator) -> None:
    path, egg = paper
    eula = next(v for v in egg["variables"] if v["env_variable"] == "EULA")
    eula["default_value"] = "maybe"
    assert any("EULA: default value 'maybe' is not one of true,false" in e for e in errors_for(write(path, egg), validator))


def test_config_files_must_be_json(paper, validator) -> None:
    path, egg = paper
    egg["config"]["files"] = "{not json"
    assert any("config.files is not valid JSON" in e for e in errors_for(write(path, egg), validator))


def test_config_parser_must_be_supported(paper, validator) -> None:
    path, egg = paper
    egg["config"]["files"] = json.dumps({"server.properties": {"parser": "toml", "find": {"a": "b"}}})
    assert any("parser must be one of" in e for e in errors_for(write(path, egg), validator))


def test_startup_done_required(paper, validator) -> None:
    path, egg = paper
    egg["config"]["startup"] = "{}"
    assert any("config.startup.done" in e for e in errors_for(write(path, egg), validator))


def test_install_script_out_of_sync(paper, validator) -> None:
    path, egg = paper
    egg["scripts"]["installation"]["script"] += "\necho drift\n"
    assert any("differs from install.sh" in e for e in errors_for(write(path, egg), validator))


def test_invalid_json_file(tmp_path: Path, validator) -> None:
    bad = tmp_path / "egg-bad.json"
    bad.write_text("{", encoding="utf-8")
    assert any("cannot read JSON" in e for e in errors_for(bad, validator))


@pytest.mark.parametrize(
    ("value", "rules", "ok"),
    [
        ("latest", "required|string|max:20|regex:/^(latest)?([0-9]+(\\.[0-9]+){1,2})?$/|not_regex:/^latest./", True),
        ("1.21.4", "required|string|max:20|regex:/^(latest)?([0-9]+(\\.[0-9]+){1,2})?$/|not_regex:/^latest./", True),
        ("latest1.2", "required|string|max:20|regex:/^(latest)?([0-9]+(\\.[0-9]+){1,2})?$/|not_regex:/^latest./", False),
        ("abc", "required|string|max:20|regex:/^(latest)?([0-9]+(\\.[0-9]+){1,2})?$/|not_regex:/^latest./", False),
        ("2048", "required|integer|between:512,65536", True),
        ("100", "required|integer|between:512,65536", False),
        ("1", "required|boolean", True),
        ("yes", "required|boolean", False),
        ("https://github.com/a/b", "nullable|string|url", True),
        ("github.com/a/b", "nullable|string|url", False),
        ("", "nullable|string|url", True),
        ("", "required|string", False),
        ("toolong", "required|string|max:3", False),
        ("Ab_1-x", "required|alpha_dash", True),
        ("CASE", "required|regex:/^case$/i", True),
    ],
)
def test_check_value(value: str, rules: str, ok: bool) -> None:
    assert (validate.check_value(value, validate.split_rules(rules)) == []) is ok


def test_php_regex_rejects_bad_flags() -> None:
    with pytest.raises(ValueError):
        validate.php_regex("/abc/z")


def test_main_exit_codes(paper, tmp_path: Path, capsys) -> None:
    path, egg = paper
    assert validate.main([str(path)]) == 0
    egg["startup"] = "{{MISSING}}"
    assert validate.main([str(write(path, egg))]) == 1
    assert "0/1 eggs valid" in capsys.readouterr().out


def test_strict_turns_warnings_into_failures() -> None:
    discord = ROOT / "eggs" / "discord-bot" / "egg-discord-bot.json"
    assert validate.main([str(discord)]) == 0
    assert validate.main(["--strict", str(discord)]) == 1


def test_sync_embeds_script_and_rewrites_owner(paper) -> None:
    path, egg = paper
    egg["scripts"]["installation"]["script"] = "stale"
    write(path, egg)
    old, new = sync.sync_egg(path, owner="Someone")
    synced = json.loads(new)
    assert synced["scripts"]["installation"]["script"] == (path.parent / "install.sh").read_text(encoding="utf-8")
    assert all(i.startswith("ghcr.io/someone/ptero-yolks:") for i in synced["docker_images"].values())
    assert old != new


def test_repository_is_in_sync() -> None:
    assert sync.main(["--check"]) == 0


def test_broken_fixture_reports_every_problem(validator) -> None:
    errors = errors_for(ROOT / "tests" / "fixtures" / "egg-broken.json", validator)
    joined = "\n".join(errors)
    assert "config.files is not valid JSON" in joined
    assert "'|' inside a regex" in joined
    assert "EULA: default value 'yes'" in joined
    assert "{{GAME_PORT}}" in joined
