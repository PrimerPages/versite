from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tests.helpers import commit_file, git
from versite.git_utils import GitError, branch_worktree, ensure_branch_ready


@pytest.mark.parametrize("state", ["matching", "ahead", "behind", "diverged"])
def test_synchronize_deployment_branch_without_losing_local_work(
    git_repo: Path, remote_writer: Path, state: str,
) -> None:
    if state in {"ahead", "diverged"}:
        with branch_worktree(git_repo, "gh-pages", ignore_remote_status=True) as worktree:
            commit_file(worktree, "local.html", "Local deployment")
    if state in {"behind", "diverged"}:
        commit_file(remote_writer, "remote.html", "Remote deployment")
        git(remote_writer, "push", "origin", "gh-pages")

    original_branch = git(git_repo, "rev-parse", "gh-pages")
    original_head = git(git_repo, "rev-parse", "HEAD")
    (git_repo / "README.md").write_text("Uncommitted source edits")
    (git_repo / "untracked.txt").write_text("Untracked source file")

    if state == "diverged":
        with pytest.raises(GitError, match="diverged"):
            ensure_branch_ready(git_repo, "gh-pages", "origin", fetch=True)
    else:
        ensure_branch_ready(git_repo, "gh-pages", "origin", fetch=True)

    expected = git(remote_writer, "rev-parse", "HEAD") if state == "behind" else original_branch
    assert git(git_repo, "rev-parse", "gh-pages") == expected
    assert git(git_repo, "rev-parse", "HEAD") == original_head
    assert git(git_repo, "branch", "--show-current") == "main"
    assert (git_repo / "README.md").read_text() == "Uncommitted source edits"
    assert (git_repo / "untracked.txt").read_text() == "Untracked source file"
    if state == "behind":
        with branch_worktree(git_repo, "gh-pages") as worktree:
            assert (worktree / "remote.html").read_text() == "Remote deployment"
            commit_file(worktree, "next.html", "Next deployment")
            git(worktree, "push", "origin", "gh-pages")


def test_synchronize_branch_with_narrow_remote_fetch_configuration(
    git_repo: Path, remote_writer: Path,
) -> None:
    git(git_repo, "config", "remote.origin.fetch", "+refs/heads/main:refs/remotes/origin/main")
    commit_file(remote_writer, "remote.html", "New deployment")
    git(remote_writer, "push", "origin", "gh-pages")

    ensure_branch_ready(git_repo, "gh-pages", "origin", fetch=True)

    assert git(git_repo, "rev-parse", "gh-pages") == git(remote_writer, "rev-parse", "HEAD")


def test_synchronize_creates_missing_branch_in_a_single_branch_clone(
    git_repo: Path, remote_writer: Path, tmp_path: Path,
) -> None:
    clone = tmp_path / "single-branch"
    remote = git(git_repo, "remote", "get-url", "origin")
    git(tmp_path, "clone", "--single-branch", "--branch", "main", remote, str(clone))

    ensure_branch_ready(clone, "gh-pages", "origin", fetch=True)

    assert git(clone, "rev-parse", "gh-pages") == git(remote_writer, "rev-parse", "HEAD")
    assert git(clone, "branch", "--show-current") == "main"


def test_ignore_remote_status_leaves_branch_and_remote_tracking_ref_unchanged(
    git_repo: Path, remote_writer: Path,
) -> None:
    original = git(git_repo, "rev-parse", "gh-pages")
    commit_file(remote_writer, "remote.html", "Remote deployment")
    git(remote_writer, "push", "origin", "gh-pages")

    ensure_branch_ready(git_repo, "gh-pages", "origin", ignore_remote_status=True)

    assert git(git_repo, "rev-parse", "gh-pages") == original
    assert git(git_repo, "rev-parse", "origin/gh-pages") == original


def test_synchronization_refuses_to_move_a_checked_out_branch(
    git_repo: Path, remote_writer: Path,
) -> None:
    commit_file(remote_writer, "remote.html", "Remote deployment")
    git(remote_writer, "push", "origin", "gh-pages")
    git(git_repo, "checkout", "gh-pages")
    original = git(git_repo, "rev-parse", "HEAD")
    page = git_repo / "1.0/index.html"
    page.write_text("Uncommitted documentation")

    with pytest.raises(subprocess.CalledProcessError):
        ensure_branch_ready(git_repo, "gh-pages", "origin", fetch=True)

    assert git(git_repo, "rev-parse", "HEAD") == original
    assert git(git_repo, "rev-parse", "gh-pages") == original
    assert page.read_text() == "Uncommitted documentation"


def test_default_uses_cached_refs_without_fetching(
    git_repo: Path, remote_writer: Path, monkeypatch,
) -> None:
    original = git(git_repo, "rev-parse", "gh-pages")
    commit_file(remote_writer, "remote.html", "Remote deployment")
    git(remote_writer, "push", "origin", "gh-pages")
    real_run = subprocess.run

    def local_only(args, **kwargs):
        assert args[:2] != ["git", "ls-remote"]
        if args[:2] == ["git", "fetch"]:
            assert args[2] == "."
        return real_run(args, **kwargs)

    monkeypatch.setattr(subprocess, "run", local_only)
    ensure_branch_ready(git_repo, "gh-pages", "origin")
    assert git(git_repo, "rev-parse", "gh-pages") == original
    assert git(git_repo, "rev-parse", "origin/gh-pages") == original

    # An explicit Git fetch makes the remote update available to local checks.
    real_run(["git", "fetch", "origin"], cwd=git_repo, check=True, capture_output=True)
    ensure_branch_ready(git_repo, "gh-pages", "origin")
    assert git(git_repo, "rev-parse", "gh-pages") == git(remote_writer, "rev-parse", "HEAD")


def test_explicit_fetch_reports_failure(git_repo: Path, tmp_path: Path) -> None:
    git(git_repo, "remote", "add", "origin", str(tmp_path / "missing.git"))
    original = git(git_repo, "rev-parse", "gh-pages")
    with pytest.raises(GitError, match="could not fetch"):
        ensure_branch_ready(git_repo, "gh-pages", "origin", fetch=True)
    assert git(git_repo, "rev-parse", "gh-pages") == original
