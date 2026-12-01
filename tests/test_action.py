from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
import yaml


@pytest.mark.parametrize("fetch,push", [(False, False), (True, False), (False, True), (True, True)])
def test_action_passes_independent_fetch_and_push_flags(tmp_path: Path, fetch: bool, push: bool) -> None:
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
        VERSITE_DEFAULT_TO="latest", VERSITE_FETCH=str(fetch).lower(),
        VERSITE_PUSH=str(push).lower(),
    )
    subprocess.run(["bash", "-c", step["run"]], env=env, check=True, capture_output=True, text=True)
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    assert [call[0] for call in calls] == ["deploy", "set-default"]
    for call in calls:
        assert ("--fetch" in call) is fetch
        assert ("--push" in call) is push
    assert calls[0][calls[0].index("--site-dir") + 1] == "built site"
