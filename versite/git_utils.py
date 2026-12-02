from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path


_quiet_output: ContextVar[bool] = ContextVar("quiet_git_output", default=False)


@contextmanager
def quiet_git_output(enabled: bool = True) -> Generator[None, None, None]:
    token = _quiet_output.set(enabled)
    try:
        yield
    finally:
        _quiet_output.reset(token)


class GitError(RuntimeError):
    pass


def git_root(cwd: str | Path | None = None) -> Path:
    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    )
    return Path(result.stdout.strip())


def run_git(
    repo: str | Path,
    *args: str,
    cwd: str | Path | None = None,
    capture_output: bool = False,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    quiet = _quiet_output.get() and not capture_output
    capture = capture_output or quiet
    result = subprocess.run(
        ["git", *args],
        cwd=cwd or repo,
        # Uncaptured Git output is diagnostic; reserve stdout for CLI results.
        stdout=subprocess.PIPE if capture else 2,
        stderr=subprocess.PIPE if capture else None,
        text=True,
    )
    if quiet and result.returncode != 0:
        print(result.stdout or "", end="", file=sys.stderr)
        print(result.stderr or "", end="", file=sys.stderr)
    if check:
        result.check_returncode()
    return result


def ref_exists(repo: str | Path, ref: str) -> bool:
    result = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", ref],
        cwd=repo,
        capture_output=True,
        text=True,
    )
    return result.returncode == 0


def ensure_branch_ready(
    repo: str | Path,
    branch: str,
    remote: str,
    ignore_remote_status: bool = False,
    *,
    fetch: bool = False,
) -> None:
    local_ref = f"refs/heads/{branch}"
    remote_ref = f"refs/remotes/{remote}/{branch}"

    if fetch:
        result = subprocess.run(
            ["git", "fetch", remote, f"refs/heads/{branch}:{remote_ref}"],
            cwd=repo,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            # An absent branch is expected before the first publication.
            probe = subprocess.run(
                ["git", "ls-remote", "--exit-code", "--heads", remote, f"refs/heads/{branch}"],
                cwd=repo, capture_output=True, text=True,
            )
            if probe.returncode == 2:
                return
            detail = result.stderr.strip() or probe.stderr.strip()
            raise GitError(f"could not fetch '{branch}' from '{remote}': {detail}")

    if not ref_exists(repo, local_ref) and ref_exists(repo, remote_ref):
        run_git(repo, "branch", branch, remote_ref)

    if ignore_remote_status or not ref_exists(repo, local_ref) or not ref_exists(repo, remote_ref):
        return

    local_sha = run_git(repo, "rev-parse", local_ref, capture_output=True).stdout.strip()
    remote_sha = run_git(repo, "rev-parse", remote_ref, capture_output=True).stdout.strip()
    if local_sha == remote_sha:
        return

    ahead = subprocess.run(
        ["git", "merge-base", "--is-ancestor", remote_sha, local_sha],
        cwd=repo,
    )
    behind = subprocess.run(
        ["git", "merge-base", "--is-ancestor", local_sha, remote_sha],
        cwd=repo,
    )
    if behind.returncode == 0:
        # A local fetch enforces a fast-forward and refuses checked-out branches.
        run_git(repo, "fetch", ".", f"{remote_ref}:{local_ref}")
        return
    if ahead.returncode != 0:
        raise GitError(
            f"local branch '{branch}' diverged from {remote}/{branch}; resolve it or use --ignore-remote-status"
        )


def _clear_directory(path: Path) -> None:
    for child in path.iterdir():
        if child.name == ".git":
            continue
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink()


@contextmanager
def branch_worktree(
    repo: str | Path,
    branch: str,
    remote: str = "origin",
    ignore_remote_status: bool = False,
    *,
    fetch: bool = False,
) -> Generator[Path, None, None]:
    repo_path = Path(repo)
    ensure_branch_ready(repo_path, branch, remote, ignore_remote_status, fetch=fetch)
    safe_branch = branch.replace("/", "-")
    tempdir = Path(tempfile.mkdtemp(prefix=f"versite-{safe_branch}-"))
    has_branch = ref_exists(repo_path, f"refs/heads/{branch}")
    try:
        if has_branch:
            run_git(repo_path, "worktree", "add", "--detach", str(tempdir), branch)
            run_git(repo_path, "checkout", branch, cwd=tempdir)
        else:
            run_git(repo_path, "worktree", "add", "--detach", str(tempdir), "HEAD")
            run_git(repo_path, "checkout", "--orphan", branch, cwd=tempdir)
            _clear_directory(tempdir)
        yield tempdir
    finally:
        run_git(repo_path, "worktree", "remove", "--force", str(tempdir), check=False)
        shutil.rmtree(tempdir, ignore_errors=True)


def commit_all(repo: str | Path, message: str, allow_empty: bool = False) -> bool:
    run_git(repo, "add", "-A", cwd=repo)
    status = run_git(repo, "status", "--porcelain", cwd=repo, capture_output=True).stdout.strip()
    if not status and not allow_empty:
        return False
    command = ["commit", "-m", message]
    if allow_empty:
        command.append("--allow-empty")
    run_git(repo, *command, cwd=repo)
    return True


def push_branch(repo: str | Path, remote: str, branch: str) -> None:
    run_git(repo, "push", remote, branch, cwd=repo)
