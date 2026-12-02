from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
import yaml


@pytest.mark.parametrize("default_to", ["", "latest"])
@pytest.mark.parametrize("fetch,push", [(False, False), (True, False), (False, True), (True, True)])
def test_action_forwards_shared_and_deploy_options(
    tmp_path: Path, fetch: bool, push: bool, default_to: str,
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
        VERSITE_DEFAULT_TO=default_to, VERSITE_FETCH=str(fetch).lower(),
        VERSITE_PUSH=str(push).lower(), VERSITE_ALIASES="latest stable",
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
        assert ("--fetch" in call) is fetch
        assert ("--push" in call) is push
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
