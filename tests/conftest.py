from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from tests.helpers import git


@pytest.fixture
def git_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-b", "main")
    git(repo, "config", "user.name", "Versite Tests")
    git(repo, "config", "user.email", "versite@example.com")
    (repo / "README.md").write_text("seed\n", encoding="utf-8")
    git(repo, "add", "README.md")
    git(repo, "commit", "-m", "seed")
    git(repo, "checkout", "--orphan", "gh-pages")
    for child in repo.iterdir():
        if child.name == ".git":
            continue
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()
    versions = [
        {"version": "1.0", "title": "1.0", "aliases": ["latest"], "properties": {"channel": "stable"}}
    ]
    (repo / "versions.json").write_text(json.dumps(versions, indent=2) + "\n", encoding="utf-8")
    site = repo / "1.0"
    site.mkdir()
    (site / "index.html").write_text("<h1>1.0</h1>", encoding="utf-8")
    latest = repo / "latest"
    latest.mkdir()
    (latest / "index.html").write_text("latest", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-m", "gh-pages seed")
    git(repo, "checkout", "main")
    monkeypatch.chdir(repo)
    return repo


@pytest.fixture
def remote_writer(git_repo: Path, tmp_path: Path) -> Path:
    remote = tmp_path / "origin.git"
    git(tmp_path, "init", "--bare", "--initial-branch=main", str(remote))
    git(git_repo, "remote", "add", "origin", str(remote))
    git(git_repo, "push", "origin", "main", "gh-pages")
    writer = tmp_path / "writer"
    git(tmp_path, "clone", "--branch", "gh-pages", str(remote), str(writer))
    git(writer, "config", "user.name", "Remote Writer")
    git(writer, "config", "user.email", "writer@example.com")
    return writer


@pytest.fixture
def built_site(tmp_path: Path) -> Path:
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text("Updated content")
    return site
