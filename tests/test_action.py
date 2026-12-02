from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

from tests.helpers import commit_file, git


@pytest.mark.parametrize("default_to", ["", "latest"])
@pytest.mark.parametrize("fetch", [None, False, True])
@pytest.mark.parametrize("push", [None, False, True])
def test_action_forwards_shared_and_deploy_options(
    tmp_path: Path, fetch: bool | None, push: bool | None, default_to: str,
) -> None:
    action = yaml.safe_load((Path(__file__).resolve().parents[1] / "action.yml").read_text())
    step = next(step for step in action["runs"]["steps"] if step["name"] == "Deploy site")
    log = tmp_path / "calls.jsonl"
    command = tmp_path / "versite"
    command.write_text(
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        "with open(os.environ['CALL_LOG'], 'a') as output:\n"
        "    output.write(json.dumps(sys.argv[1:]) + '\\n')\n"
    )
    command.chmod(0o755)
    env = dict(os.environ, **{name: "" for name in step["env"]})
    env.update(
        PATH=f"{tmp_path}:{env['PATH']}", CALL_LOG=str(log),
        VERSITE_VERSION="2.0", VERSITE_SITE_DIR="built site",
        VERSITE_DEFAULT_TO=default_to, VERSITE_FETCH="" if fetch is None else str(fetch).lower(),
        VERSITE_PUSH="" if push is None else str(push).lower(), VERSITE_ALIASES="latest stable",
        VERSITE_CONFIG_FILE="settings file.yml", VERSITE_REMOTE="upstream",
        VERSITE_BRANCH="docs/releases", VERSITE_DEPLOY_PREFIX="docs path",
        VERSITE_REDIRECT_TEMPLATE="redirect template.html", VERSITE_ALLOW_EMPTY="true",
        VERSITE_IGNORE_REMOTE_STATUS="true", VERSITE_MESSAGE="Release notes with spaces",
        VERSITE_ALIAS_TYPE="copy",
    )
    subprocess.run(["bash", "-c", step["run"]], env=env, check=True, capture_output=True, text=True)
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    assert [call[0] for call in calls] == (["deploy", "set-default"] if default_to else ["deploy"])
    for call in calls:
        assert ("--fetch" in call) is (fetch is True)
        assert ("--no-fetch" in call) is (fetch is False)
        assert ("--push" in call) is (push is True)
        assert ("--no-push" in call) is (push is False)
        assert "--allow-empty" in call
        assert "--ignore-remote-status" in call
        for flag, value in {
            "--config-file": "settings file.yml", "--remote": "upstream",
            "--branch": "docs/releases", "--deploy-prefix": "docs path",
            "-T": "redirect template.html",
        }.items():
            assert call[call.index(flag) + 1] == value
    assert calls[0][calls[0].index("--site-dir") + 1] == "built site"
    assert calls[0][:4] == ["deploy", "2.0", "latest", "stable"]
    assert calls[0][calls[0].index("--message") + 1] == "Release notes with spaces"
    assert calls[0][calls[0].index("--alias-type") + 1] == "copy"
    if default_to:
        assert calls[1][1] == default_to
        assert "--message" not in calls[1]
        assert "--alias-type" not in calls[1]
        assert "--site-dir" not in calls[1]


@pytest.mark.parametrize("override", [None, False, True])
def test_boolean_inputs_override_or_inherit_configuration(
    git_repo: Path, built_site: Path, remote_writer: Path, tmp_path: Path, override: bool | None,
) -> None:
    root = Path(__file__).resolve().parents[1]
    action = yaml.safe_load((root / "action.yml").read_text())
    step = next(step for step in action["runs"]["steps"] if step["name"] == "Deploy site")
    remote = Path(git(git_repo, "remote", "get-url", "origin"))
    tracking_before = git(git_repo, "rev-parse", "origin/gh-pages")
    commit_file(remote_writer, "remote.html", "Remote deployment")
    git(remote_writer, "push", "origin", "gh-pages")
    published_before = git(remote, "rev-parse", "gh-pages")
    (git_repo / "versite.yml").write_text("push: true\nfetch: true\n")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    command = bin_dir / "versite"
    command.write_text(
        f"#!{sys.executable}\nfrom versite.cli import main\nraise SystemExit(main())\n"
    )
    command.chmod(0o755)
    inputs: dict[str, str | bool] = {
        "version": "2.0", "site-dir": str(built_site),
        "aliases": "latest", "default-to": "latest",
    }
    if override is not None:
        inputs.update(push=override, fetch=override)
    env = dict(os.environ)
    for variable, expression in step["env"].items():
        name = expression.removeprefix("${{ inputs.").removesuffix(" }}")
        value = inputs.get(name, action["inputs"][name].get("default", ""))
        env[variable] = str(value).lower() if isinstance(value, bool) else str(value)
    env["PATH"] = str(bin_dir) + os.pathsep + env["PATH"]
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(root), env.get("PYTHONPATH")]))

    result = subprocess.run(
        ["bash", "-c", step["run"]], cwd=git_repo, env=env, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    local = git(git_repo, "rev-parse", "gh-pages")
    assert git(git_repo, "show", "gh-pages:2.0/index.html") == "Updated content"
    assert 'href="./latest/"' in git(git_repo, "show", "gh-pages:index.html")
    if override is False:
        assert git(remote, "rev-parse", "gh-pages") == published_before
        assert git(git_repo, "rev-parse", "origin/gh-pages") == tracking_before
        assert "remote.html" not in git(git_repo, "ls-tree", "--name-only", "gh-pages").splitlines()
    else:
        assert git(remote, "rev-parse", "gh-pages") == local
        assert git(git_repo, "show", "gh-pages:remote.html") == "Remote deployment"
