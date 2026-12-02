from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any


def git(repo: Path, *args: str, strip: bool = True) -> str:
    output = subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True,
    ).stdout
    return output.strip() if strip else output


def commit_file(repo: Path, name: str, content: str) -> None:
    (repo / name).write_text(content)
    git(repo, "add", name)
    git(repo, "commit", "-m", f"Update {name}")


def show_file(repo: Path, branch: str, path: str) -> str:
    return git(repo, "show", f"{branch}:{path}", strip=False)


def version_record(repo: Path, version: str, prefix: str = "") -> dict[str, Any]:
    manifest = str(Path(prefix) / "versions.json")
    records = json.loads(git(repo, "show", f"gh-pages:{manifest}"))
    return next(record for record in records if record["version"] == version)


def properties(repo: Path, version: str = "1.0") -> Any:
    return version_record(repo, version)["properties"]


def run_cli(repo: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    source_root = Path(__file__).resolve().parents[1]
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(source_root), env.get("PYTHONPATH")]))
    return subprocess.run(
        [sys.executable, "-m", "versite.cli", *args, "--ignore-remote-status"],
        cwd=repo, env=env, capture_output=True, text=True,
    )
