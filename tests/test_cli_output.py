from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


@pytest.mark.parametrize(
    "args,expected",
    [
        (["list"], [{"version": "1.0", "title": "1.0", "aliases": ["latest"], "properties": {"channel": "stable"}}]),
        (["list", "--json"], [{"version": "1.0", "title": "1.0", "aliases": ["latest"], "properties": {"channel": "stable"}}]),
        (["list", "latest", "--json"], {"version": "1.0", "title": "1.0", "aliases": ["latest"], "properties": {"channel": "stable"}}),
        (["props", "1.0", "--json"], {"channel": "stable"}),
        (["props", "latest", "channel", "--json"], "stable"),
        (["props", "1.0", "--set", "hidden=true", "--json"], {"channel": "stable", "hidden": True}),
    ],
)
@pytest.mark.parametrize("quiet", [False, True])
def test_json_stdout_contains_only_command_result(git_repo: Path, args: list[str], expected, quiet: bool) -> None:
    result = _run_cli(git_repo, (["--quiet"] if quiet else []) + args)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == expected
    if quiet:
        assert result.stderr == ""
    else:
        assert "HEAD is now at" in result.stderr


def test_empty_deployment_branch_has_clean_json_stdout(git_repo: Path) -> None:
    subprocess.run(["git", "branch", "-D", "gh-pages"], cwd=git_repo, check=True, capture_output=True)
    result = _run_cli(git_repo, ["list", "--json"])
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == []
    assert "HEAD is now at" in result.stderr


@pytest.mark.parametrize("quiet", [False, True])
def test_cli_failure_keeps_stdout_empty(git_repo: Path, quiet: bool) -> None:
    result = _run_cli(git_repo, (["--quiet"] if quiet else []) + ["list", "missing", "--json"])
    assert result.returncode == 1
    assert result.stdout == ""
    assert "versite:" in result.stderr


def _run_cli(repo: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    source_root = Path(__file__).resolve().parents[1]
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(source_root), env.get("PYTHONPATH")]))
    return subprocess.run(
        [sys.executable, "-m", "versite.cli", *args, "--ignore-remote-status"],
        cwd=repo, env=env, capture_output=True, text=True,
    )


def test_quiet_keeps_git_failure_details(git_repo: Path) -> None:
    result = _run_cli(git_repo, ["-q", "props", "1.0", "--set", "hidden=true", "--push"])
    assert result.returncode == 1
    assert result.stdout == ""
    assert "does not appear to be a git repository" in result.stderr
    assert "versite:" in result.stderr
    assert "HEAD is now at" not in result.stderr


def test_quiet_does_not_affect_later_invocations(git_repo: Path, capfd) -> None:
    from versite.cli import main

    assert main(["--quiet", "list"]) == 0
    quiet = capfd.readouterr()
    assert json.loads(quiet.out)[0]["version"] == "1.0"
    assert quiet.err == ""
    assert main(["list"]) == 0
    assert "HEAD is now at" in capfd.readouterr().err
