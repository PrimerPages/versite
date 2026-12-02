from __future__ import annotations

import io
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from versite.cli import main


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True,
    ).stdout.strip()


def _properties(repo: Path):
    records = json.loads(_git(repo, "show", "gh-pages:versions.json"))
    return next(record["properties"] for record in records if record["version"] == "1.0")


@pytest.mark.parametrize("operation", ["set", "set-all"])
def test_set_json_values(git_repo: Path, operation: str) -> None:
    value = {"hidden": True, "tags": ["stable", "supported"], "count": 2, "url": None}
    raw = json.dumps(value)
    options = ["--set-all", raw] if operation == "set-all" else ["--set", f"metadata={raw}"]

    assert main(["props", "latest", *options]) == 0

    expected = value if operation == "set-all" else {"channel": "stable", "metadata": value}
    assert _properties(git_repo) == expected


@pytest.mark.parametrize("source", ["file", "environment"])
def test_shell_can_supply_json_from_files_or_ci_variables(git_repo: Path, source: str) -> None:
    source_root = str(Path(__file__).resolve().parents[1])
    value = {"hidden": False, "channel": "ci"}
    settings = git_repo / "property settings.json"
    settings.write_text(json.dumps(value))
    env = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join([source_root, os.environ.get("PYTHONPATH", "")]),
        "PROPERTIES_JSON": json.dumps(value),
    }
    command = '"$1" -m versite.cli props 1.0 --set-all '
    command += '"$(cat "$2")"' if source == "file" else '"$PROPERTIES_JSON"'
    result = subprocess.run(
        ["bash", "-c", command, "versite-shell-test", sys.executable, str(settings)],
        cwd=git_repo, env=env, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert _properties(git_repo) == value


@pytest.mark.parametrize("reverse", [False, True])
def test_property_edits_are_grouped_with_one_commit_and_push(git_repo: Path, monkeypatch, reverse: bool) -> None:
    previous = _git(git_repo, "rev-parse", "gh-pages")
    pushes = []
    monkeypatch.setattr("versite.commands.push_branch", lambda *args: pushes.append(args))

    edits = [
        ["--set-all", '{"old": true}'], ["--delete", "old"],
        ["--set", "hidden=false"], ["--set-string", "label=true"],
    ]
    if reverse:
        edits.reverse()
    assert main(["props", "1.0", *[arg for edit in edits for arg in edit], "--push"]) == 0

    assert _properties(git_repo) == {"hidden": False, "label": "true"}
    assert _git(git_repo, "rev-list", "--count", f"{previous}..gh-pages") == "1"
    assert len(pushes) == 1


@pytest.mark.parametrize("value", [
    " true ", "@settings.json", "-", "null", "001", "a\tb", "\tleading", "trailing\t",
])
def test_set_string_preserves_literal_values(git_repo: Path, value: str) -> None:
    assert main(["props", "1.0", "--set-string", f"label={value}"]) == 0
    assert _properties(git_repo)["label"] == value


def test_metadata_property_edits_and_reads(git_repo: Path, capsys) -> None:
    assert main(["props", "1.0", "--set", 'metadata={"hidden":true}']) == 0
    assert main(["props", "1.0", "--set-string", "label=stable"]) == 0
    assert main(["props", "1.0", "--delete", "channel"]) == 0
    assert _properties(git_repo) == {"metadata": {"hidden": True}, "label": "stable"}
    capsys.readouterr()
    previous = _git(git_repo, "rev-parse", "gh-pages")
    assert main(["props", "latest", "metadata.hidden", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) is True
    assert _git(git_repo, "rev-parse", "gh-pages") == previous


def test_delete_flag_handles_property_names_ending_in_a_dash(git_repo: Path) -> None:
    assert main(["props", "1.0", "--set", "old-=true"]) == 0
    assert main(["props", "1.0", "old-", "--json"]) == 0
    assert _properties(git_repo)["old-"] is True
    assert main(["props", "1.0", "--delete", "old-"]) == 0
    assert _properties(git_repo) == {"channel": "stable"}


@pytest.mark.parametrize("options", [
    ["--set", "hidden=not-json"],
    ["--set", 'label="a\tb"'],
    ["--set", "broken..path=true"],
    ["--set", "missing-assignment"],
    ["--set-all", "{broken}"],
    ["--set-all", "{invalid}"],
    ["--set", '["key"]trailing=true'],
    ["--set-all", "@missing.json"],
    ["--set-all", "@invalid.json"],
    ["--set", "hidden=true", "--delete", "channel.missing"],
    ["--delete", "[head]"],
    ["channel", "--set", "hidden=true"],
    ["hidden=true"],
    ["channel=stable"],
    ["metadata.hidden=true"],
    ["channel..missing"],
    ["metadata=not-json"],
    ['metadata={"hidden":true}'],
    ["metadata=@invalid.json"],
    ["metadata=-"],
])
def test_invalid_property_edits_leave_deployed_metadata_unchanged(
    git_repo: Path, options: list[str], capsys,
) -> None:
    (git_repo / "invalid.json").write_text("not json")
    previous = _git(git_repo, "rev-parse", "gh-pages")
    assert main(["props", "1.0", *options]) == 1
    assert "versite:" in capsys.readouterr().err
    assert _git(git_repo, "rev-parse", "gh-pages") == previous
    assert _properties(git_repo) == {"channel": "stable"}


@pytest.mark.parametrize("options", [
    ["--set-all", "@properties.json"],
    ["--set", "metadata=@properties.json"],
    ["--set-all", "-"],
    ["--set", "metadata=-"],
])
def test_property_values_do_not_read_files_or_stdin(
    git_repo: Path, monkeypatch, options: list[str],
) -> None:
    (git_repo / "properties.json").write_text('{"hidden": true}')
    monkeypatch.setattr(sys, "stdin", io.StringIO('{"hidden": true}'))
    previous = _git(git_repo, "rev-parse", "gh-pages")
    assert main(["props", "1.0", *options]) == 1
    assert _git(git_repo, "rev-parse", "gh-pages") == previous
    assert _properties(git_repo) == {"channel": "stable"}


@pytest.mark.parametrize("value", [
    None, False, True, 0, 2.5, "", "stable", [], ["stable", {"supported": True}], {},
])
@pytest.mark.parametrize("command", ["props", "deploy"])
def test_all_json_property_roots_survive_save_reload_and_metadata_updates(
    git_repo: Path, tmp_path: Path, value, command: str,
) -> None:
    if command == "deploy":
        site = tmp_path / "site"
        site.mkdir()
        (site / "index.html").write_text("New content")
        args = ["deploy", "1.0", "--site-dir", str(site), "--prop-set-all", json.dumps(value)]
    else:
        args = ["props", "1.0", "--set-all", json.dumps(value)]
    assert main(args) == 0
    assert main(["retitle", "1.0", "Supported release"]) == 0
    actual = _properties(git_repo)
    assert actual == value
    assert type(actual) is type(value)


def test_quoted_paths_and_list_insertion_work_in_cli_and_deployment(git_repo: Path, tmp_path: Path):
    assert main([
        "props", "1.0", "--set-all", "null", "--set", 'release["support.status"]=true',
        "--set-string", '["key=value"]=stable',
        "--set", 'links[tail]={"url":"/guide/"}', "--set", 'links[head]="/start/"',
    ]) == 0
    assert _properties(git_repo) == {
        "release": {"support.status": True}, "key=value": "stable",
        "links": ["/start/", {"url": "/guide/"}],
    }
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text("Updated documentation")
    assert main([
        "deploy", "1.0", "--site-dir", str(site),
        "--prop-set", 'links[tail]="/api/"', "--prop-delete", 'release["support.status"]',
    ]) == 0
    assert _properties(git_repo) == {
        "release": {}, "key=value": "stable", "links": ["/start/", {"url": "/guide/"}, "/api/"],
    }


@pytest.mark.parametrize("key", ["key=value", "key\tvalue"])
def test_quoted_keys_can_be_read_as_properties(git_repo: Path, capsys, key: str):
    assert main(["props", "1.0", "--set", f'["{key}"]=true']) == 0
    capsys.readouterr()
    assert main(["props", "1.0", f'["{key}"]', "--json"]) == 0
    assert json.loads(capsys.readouterr().out) is True


def test_root_arrays_support_numeric_edits_and_insertion(git_repo: Path):
    assert main([
        "props", "1.0", "--set-all", '[{"channel":"stable"}]',
        "--set-string", "[0].channel=lts", "--set", '[tail]="next"',
    ]) == 0
    assert _properties(git_repo) == [{"channel": "lts"}, "next"]
    assert main(["props", "1.0", "--delete", "[-1]"]) == 0
    assert _properties(git_repo) == [{"channel": "lts"}]


def test_clear_all_properties_stores_null_and_new_fields_can_be_created(git_repo: Path):
    assert main(["props", "1.0", "--delete-all"]) == 0
    assert _properties(git_repo) is None
    assert main(["props", "1.0", "--set", "hidden=true"]) == 0
    assert _properties(git_repo) == {"hidden": True}


def test_missing_properties_read_as_null_and_deletion_is_a_no_op(git_repo: Path, capsys):
    # Normalize the imported manifest before checking for an unchanged commit.
    assert main(["props", "1.0", "--set-string", "channel=stable"]) == 0
    capsys.readouterr()
    previous = _git(git_repo, "rev-parse", "gh-pages")
    assert main(["props", "1.0", "missing.nested", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) is None
    assert main(["props", "1.0", "--delete", "missing"]) == 0
    assert _git(git_repo, "rev-parse", "gh-pages") == previous


@pytest.mark.parametrize("command", ["props", "deploy"])
@pytest.mark.parametrize("edits", [
    ["--set-all", "{}", "--delete-all"],
    ["--set-all", "{}", "--set-all", "null"],
    ["--delete-all", "--delete-all"],
    ["--set", "channel=1", "--set-string", "channel=stable"],
    ["--set", "channel=1", "--set", '["channel"]=2'],
    ["--delete", "channel", "--set", 'channel="stable"'],
    ["--set", "={}", "--delete-all"],
])
def test_conflicting_property_edits_do_not_commit_or_push(
    git_repo: Path, tmp_path: Path, monkeypatch, capsys, command: str, edits: list[str],
) -> None:
    previous = _git(git_repo, "rev-parse", "gh-pages")
    pushes = []
    monkeypatch.setattr("versite.commands.push_branch", lambda *args: pushes.append(args))
    if command == "deploy":
        site = tmp_path / "site"
        site.mkdir()
        (site / "index.html").write_text("New site")
        args = ["deploy", "1.0", "--site-dir", str(site)]
        edits = [arg.replace("--", "--prop-", 1) if arg.startswith("--") else arg for arg in edits]
    else:
        args = ["props", "1.0"]
    assert main([*args, *edits, "--push"]) == 1
    assert "once per command" in capsys.readouterr().err
    assert _git(git_repo, "rev-parse", "gh-pages") == previous
    assert pushes == []
