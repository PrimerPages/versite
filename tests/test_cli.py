from __future__ import annotations

import subprocess

import pytest
from click.testing import CliRunner

from versite import __version__
from versite.cli import cli, main


def test_help_command(capsys) -> None:
    assert main(["--help"]) == 0
    captured = capsys.readouterr()
    assert "deploy" in captured.out


def test_version_does_not_require_a_repository(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(cli, ["--version"])
    assert result.exit_code == 0
    assert result.output.strip() == f"versite, version {__version__}"


@pytest.mark.parametrize("shell", ["bash", "zsh", "fish"])
def test_shell_completion_source_without_config_or_repository(tmp_path, monkeypatch, shell) -> None:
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
def test_bash_completion_suggests_commands_options_and_values(tmp_path, monkeypatch, words, index, expected) -> None:
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(cli, [], prog_name="versite", env={
        "_VERSITE_COMPLETE": "bash_complete", "COMP_WORDS": words, "COMP_CWORD": index,
    })
    assert result.exit_code == 0, result.output
    assert expected in result.output.splitlines()
