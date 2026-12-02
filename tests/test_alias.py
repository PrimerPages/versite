from __future__ import annotations

import json
from pathlib import Path
import subprocess

import pytest

from versite.cli import main


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True,
    ).stdout.strip()


@pytest.mark.parametrize("alias_type", ["redirect", "copy", "symlink"])
@pytest.mark.parametrize("identifier", ["1.0", "latest"])
def test_self_alias_is_a_no_op(git_repo: Path, monkeypatch, alias_type: str, identifier: str) -> None:
    original = _git(git_repo, "rev-parse", "gh-pages")
    pushes = []
    monkeypatch.setattr("versite.commands.push_branch", lambda *args: pushes.append(args))

    assert main([
        "alias", identifier, "1.0", "--alias-type", alias_type,
        "--allow-empty", "--push",
    ]) == 0

    assert _git(git_repo, "rev-parse", "gh-pages") == original
    assert _git(git_repo, "show", "gh-pages:1.0/index.html") == "<h1>1.0</h1>"
    assert pushes == []


@pytest.mark.parametrize("alias_type", ["redirect", "copy", "symlink"])
def test_self_alias_does_not_prevent_other_aliases(
    git_repo: Path, monkeypatch, alias_type: str,
) -> None:
    original = _git(git_repo, "rev-parse", "gh-pages")
    pushes = []
    monkeypatch.setattr("versite.commands.push_branch", lambda *args: pushes.append(args))

    assert main([
        "alias", "latest", "1.0", "stable", "--alias-type", alias_type, "--push",
    ]) == 0

    assert _git(git_repo, "show", "gh-pages:1.0/index.html") == "<h1>1.0</h1>"
    manifest = json.loads(_git(git_repo, "show", "gh-pages:versions.json"))
    assert manifest[0]["aliases"] == ["latest", "stable"]
    assert _git(git_repo, "rev-list", "--count", f"{original}..gh-pages") == "1"
    assert len(pushes) == 1
    if alias_type == "symlink":
        assert _git(git_repo, "ls-tree", "gh-pages", "stable").startswith("120000")
        assert _git(git_repo, "show", "gh-pages:stable") == "1.0"
    else:
        content = _git(git_repo, "show", "gh-pages:stable/index.html")
        if alias_type == "copy":
            assert content == "<h1>1.0</h1>"
        else:
            assert 'href="../1.0/"' in content
