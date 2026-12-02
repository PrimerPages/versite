from __future__ import annotations

from pathlib import Path
import subprocess

import pytest

from versite.cli import main


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, check=True,
    ).stdout.strip()


@pytest.fixture
def built_site(tmp_path: Path) -> Path:
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text("Published content")
    return site


@pytest.mark.parametrize("prefix", ["", "docs"])
@pytest.mark.parametrize("first,second", [("feature/one", "feature"), ("feature", "feature/one")])
def test_overlapping_versions_preserve_deployment(
    git_repo: Path, built_site: Path, prefix: str, first: str, second: str, monkeypatch, capsys,
) -> None:
    options = ["--site-dir", str(built_site), "--deploy-prefix", prefix]
    assert main(["deploy", first, *options]) == 0
    original = _git(git_repo, "rev-parse", "gh-pages")
    pushes = []
    monkeypatch.setattr("versite.commands.push_branch", lambda *args: pushes.append(args))
    capsys.readouterr()

    assert main(["deploy", second, *options, "--push"]) == 1
    assert "overlaps" in capsys.readouterr().err
    assert _git(git_repo, "rev-parse", "gh-pages") == original
    assert _git(git_repo, "show", f"gh-pages:{Path(prefix) / first / 'index.html'}") == "Published content"
    assert pushes == []


@pytest.mark.parametrize("alias_type", ["redirect", "copy", "symlink"])
@pytest.mark.parametrize("argv", [
    ["alias", "feature/one", "feature"],
    ["alias", "feature/one", "feature/one/next"],
    ["alias", "feature/one", "stable"],
    ["alias", "feature/one", "stable/one/next"],
    ["deploy", "stable"],
    ["deploy", "stable/one/next"],
    ["deploy", "2.0", "preview", "preview/current"],
])
def test_overlapping_alias_paths_preserve_deployment(
    git_repo: Path, built_site: Path, alias_type: str, argv: list[str], monkeypatch, capsys,
) -> None:
    assert main([
        "deploy", "feature/one", "stable/one", "--site-dir", str(built_site),
        "--alias-type", alias_type,
    ]) == 0
    original = _git(git_repo, "rev-parse", "gh-pages")
    pushes = []
    monkeypatch.setattr("versite.commands.push_branch", lambda *args: pushes.append(args))
    capsys.readouterr()
    options = ["--site-dir", str(built_site)] if argv[0] == "deploy" else []

    assert main([*argv, *options, "--alias-type", alias_type, "--push"]) == 1
    assert "overlaps" in capsys.readouterr().err
    assert _git(git_repo, "rev-parse", "gh-pages") == original
    assert pushes == []


@pytest.mark.parametrize("alias_type", ["redirect", "copy", "symlink"])
def test_sibling_versions_and_aliases_can_be_deployed(
    git_repo: Path, built_site: Path, alias_type: str,
) -> None:
    for name in ["one", "two"]:
        assert main([
            "deploy", f"feature/{name}", f"stable/{name}", "--site-dir", str(built_site),
            "--alias-type", alias_type,
        ]) == 0
    for name in ["one", "two"]:
        assert _git(git_repo, "show", f"gh-pages:feature/{name}/index.html") == "Published content"
        assert main(["list", f"stable/{name}", "--json"]) == 0


@pytest.mark.parametrize("alias_type", ["redirect", "copy", "symlink"])
def test_deployment_cannot_replace_an_existing_alias(
    git_repo: Path, built_site: Path, alias_type: str, monkeypatch, capsys,
) -> None:
    assert main([
        "deploy", "1.0", "latest", "--site-dir", str(built_site), "--alias-type", alias_type,
    ]) == 0
    original = _git(git_repo, "rev-parse", "gh-pages")
    pushes = []
    monkeypatch.setattr("versite.commands.push_branch", lambda *args: pushes.append(args))
    (built_site / "index.html").write_text("New latest version")
    capsys.readouterr()

    assert main(["deploy", "latest", "--site-dir", str(built_site), "--push"]) == 1
    error = capsys.readouterr().err
    assert "'latest' is already an alias of '1.0'" in error
    assert "delete the alias" in error
    assert _git(git_repo, "rev-parse", "gh-pages") == original
    assert pushes == []

    assert main(["delete", "latest"]) == 0
    assert main(["deploy", "latest", "--site-dir", str(built_site)]) == 0
    assert _git(git_repo, "show", "gh-pages:latest/index.html") == "New latest version"
    assert _git(git_repo, "show", "gh-pages:1.0/index.html") == "Published content"
