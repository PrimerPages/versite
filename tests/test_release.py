from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]


def release_step(name: str) -> str:
    workflow = yaml.safe_load((ROOT / ".github/workflows/release.yml").read_text())
    return next(step["run"] for step in workflow["jobs"]["build"]["steps"] if step["name"] == name)


@pytest.mark.parametrize("event,raw,tag", [
    ("release", "v1.2.3", "v1.2.3"),
    ("release", "1.2.3", "v1.2.3"),
    ("workflow_dispatch", "v1.2.3", "v1.2.3"),
    ("workflow_dispatch", "1.2.3", "v1.2.3"),
])
@pytest.mark.parametrize("name", ["", "Release title"])
def test_resolve_release_version(tmp_path: Path, event: str, raw: str, tag: str, name: str) -> None:
    output = tmp_path / "output"
    env = dict(os.environ, EVENT_NAME=event, INPUT_VERSION=raw, RELEASE_TAG_NAME=raw,
               RELEASE_NAME=name, GITHUB_OUTPUT=str(output))
    subprocess.run(["bash", "-c", release_step("Resolve release version")], env=env, check=True, capture_output=True, text=True)
    values = dict(line.split("=", 1) for line in output.read_text().splitlines())
    assert values == {"version": "1.2.3", "release_tag": tag, "release_name": name or "v1.2.3"}


@pytest.mark.parametrize("version", ["", "latest", "1.2", "1.2.3-beta", "1.2.3\ninvalid"])
def test_invalid_release_version_stops_before_outputs(tmp_path: Path, version: str) -> None:
    output = tmp_path / "output"
    env = dict(os.environ, EVENT_NAME="workflow_dispatch", INPUT_VERSION=version,
               RELEASE_TAG_NAME="", RELEASE_NAME="", GITHUB_OUTPUT=str(output))
    result = subprocess.run(["bash", "-c", release_step("Resolve release version")], env=env, capture_output=True, text=True)
    assert result.returncode != 0
    assert "Invalid version format" in result.stdout
    assert not output.exists()


def test_bump_and_verify_project_version(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text((ROOT / "pyproject.toml").read_text())
    subprocess.run(
        ["bash", str(ROOT / ".github/bump.sh"), "--version", "9.8.7",
         "--pyproject-file", str(tmp_path / "pyproject.toml")],
        check=True, capture_output=True, text=True,
    )
    result = subprocess.run(
        ["bash", "-c", release_step("Verify version")], cwd=tmp_path,
        env=dict(os.environ, RELEASE_VERSION="9.8.7"), capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'version = "9.8.7"' in (tmp_path / "pyproject.toml").read_text()

