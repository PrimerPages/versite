from __future__ import annotations

import json
import os
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

import pytest
from click.testing import CliRunner

from tests.helpers import run_cli
from versite.cli import cli, main


def test_missing_explicit_config_stops_before_deployment(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.chdir(tmp_path)

    def unexpected_deployment(*args, **kwargs):
        pytest.fail("Deployment must not run when the requested config is missing")

    monkeypatch.setattr("versite.cli.deploy_version", unexpected_deployment)

    assert main(["deploy", "2.0", "--config-file", "production.yml"]) == 1
    error = capsys.readouterr().err
    assert "production.yml" in error
    assert "No such file" in error


class TestHelp:
    def test_help_command(self, capsys) -> None:
        assert main(["--help"]) == 0
        captured = capsys.readouterr()
        assert "deploy" in captured.out

    def test_version_does_not_require_a_repository(self, tmp_path, monkeypatch) -> None:
        monkeypatch.chdir(tmp_path)
        result = CliRunner().invoke(cli, ["--version"])
        assert result.exit_code == 0
        assert result.output.strip() == f"versite, version {version('versite')}"

    def test_version_comes_from_installed_metadata(self, tmp_path: Path) -> None:
        metadata = tmp_path / "versite-9.8.7.dist-info"
        metadata.mkdir()
        (metadata / "METADATA").write_text("Metadata-Version: 2.1\nName: versite\nVersion: 9.8.7\n")
        root = Path(__file__).resolve().parents[1]
        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(tmp_path), str(root), env.get("PYTHONPATH")]))
        result = subprocess.run(
            [sys.executable, "-m", "versite.cli", "--version"], cwd=tmp_path,
            env=env, capture_output=True, text=True,
        )
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == "versite, version 9.8.7"


class TestCompletion:
    @pytest.mark.parametrize("shell", ["bash", "zsh", "fish"])
    def test_shell_completion_source_without_config_or_repository(self, tmp_path, monkeypatch, shell) -> None:
        monkeypatch.chdir(tmp_path)
        (tmp_path / "versite.yml").write_text("invalid: [yaml")
        result = CliRunner().invoke(
            cli, [], prog_name="versite", env={"_VERSITE_COMPLETE": f"{shell}_source"},
        )
        assert result.exit_code == 0, result.output
        assert "versite" in result.output
        if shell == "bash":
            subprocess.run(["bash", "-n"], input=result.output, text=True, check=True)

    @pytest.mark.parametrize("words,index,expected", [
        ("versite dep", "1", "plain,deploy"),
        ("versite deploy --site-", "2", "plain,--site-dir"),
        ("versite deploy 2.0 --alias-type r", "4", "plain,redirect"),
        ("versite deploy 2.0 --site-dir ", "4", "dir,"),
        ("versite deploy 2.0 --config-file ", "4", "file,"),
    ])
    def test_bash_completion_suggests_commands_options_and_values(self, tmp_path, monkeypatch, words, index, expected) -> None:
        monkeypatch.chdir(tmp_path)
        result = CliRunner().invoke(cli, [], prog_name="versite", env={
            "_VERSITE_COMPLETE": "bash_complete", "COMP_WORDS": words, "COMP_CWORD": index,
        })
        assert result.exit_code == 0, result.output
        assert expected in result.output.splitlines()


class TestOutput:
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
    def test_json_stdout_contains_only_command_result(self, git_repo: Path, args: list[str], expected, quiet: bool) -> None:
        result = run_cli(git_repo, (["--quiet"] if quiet else []) + args)
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout) == expected
        if quiet:
            assert result.stderr == ""
        else:
            assert "HEAD is now at" in result.stderr

    def test_empty_deployment_branch_has_clean_json_stdout(self, git_repo: Path) -> None:
        subprocess.run(["git", "branch", "-D", "gh-pages"], cwd=git_repo, check=True, capture_output=True)
        result = run_cli(git_repo, ["list", "--json"])
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout) == []
        assert "HEAD is now at" in result.stderr

    @pytest.mark.parametrize("quiet", [False, True])
    def test_cli_failure_keeps_stdout_empty(self, git_repo: Path, quiet: bool) -> None:
        result = run_cli(git_repo, (["--quiet"] if quiet else []) + ["list", "missing", "--json"])
        assert result.returncode == 1
        assert result.stdout == ""
        assert "versite:" in result.stderr

    def test_quiet_keeps_git_failure_details(self, git_repo: Path) -> None:
        result = run_cli(git_repo, ["-q", "props", "1.0", "--set", "hidden=true", "--push"])
        assert result.returncode == 1
        assert result.stdout == ""
        assert "does not appear to be a git repository" in result.stderr
        assert "versite:" in result.stderr
        assert "HEAD is now at" not in result.stderr

    def test_quiet_does_not_affect_later_invocations(self, git_repo: Path, capfd) -> None:
        from versite.cli import main

        assert main(["--quiet", "list"]) == 0
        quiet = capfd.readouterr()
        assert json.loads(quiet.out)[0]["version"] == "1.0"
        assert quiet.err == ""
        assert main(["list"]) == 0
        assert "HEAD is now at" in capfd.readouterr().err


class TestOptions:
    @pytest.mark.parametrize("command", [
        "deploy", "list", "delete", "alias", "retitle", "props", "set-default", "serve",
    ])
    def test_help_lists_only_applicable_options(self, command: str) -> None:
        result = CliRunner().invoke(cli, [command, "--help"])
        assert result.exit_code == 0, result.output
        for option in ["--config-file", "--remote", "--branch", "--fetch", "--deploy-prefix", "--ignore-remote-status"]:
            assert option in result.output
        for option in ["--message", "--push", "--allow-empty"]:
            assert (option in result.output) == (command not in {"list", "serve"})
        assert ("--template" in result.output) == (command in {"deploy", "alias", "set-default"})

    @pytest.mark.parametrize("command", ["list", "serve"])
    @pytest.mark.parametrize("args", [
        ["--message", "Unused message"], ["-m", "Unused message"], ["--push"], ["-p"],
        ["--allow-empty"], ["--no-push"], ["--template", "unused.html"], ["-T", "unused.html"],
    ])
    def test_read_commands_reject_ignored_options(self, command: str, args: list[str]) -> None:
        result = CliRunner().invoke(cli, [command, *args])
        assert result.exit_code == 2
        assert "No such option" in result.output

    @pytest.mark.parametrize("command", ["delete", "retitle", "props"])
    @pytest.mark.parametrize("option", ["--template", "-T"])
    def test_metadata_and_deletion_commands_reject_templates(self, command: str, option: str) -> None:
        result = CliRunner().invoke(cli, [command, option, "unused.html"])
        assert result.exit_code == 2
        assert "No such option" in result.output

    @pytest.mark.parametrize("command", ["list", "serve"])
    def test_completion_excludes_mutation_options_for_read_commands(self, command: str) -> None:
        result = CliRunner().invoke(cli, [], prog_name="versite", env={
            "_VERSITE_COMPLETE": "bash_complete",
            "COMP_WORDS": f"versite {command} --", "COMP_CWORD": "2",
        })
        assert result.exit_code == 0, result.output
        completions = result.output.splitlines()
        assert "plain,--branch" in completions
        for option in ["--message", "--push", "--no-push", "--allow-empty", "--template"]:
            assert f"plain,{option}" not in completions
