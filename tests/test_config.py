from __future__ import annotations

from pathlib import Path

import pytest

from versite.config import DEFAULT_CONFIG, apply_cli_overrides, load_config


def test_load_defaults_without_file(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    config, path = load_config()
    assert path is None
    assert config["remote"] == DEFAULT_CONFIG["remote"]


def test_load_config_file(tmp_path: Path) -> None:
    config_file = tmp_path / "versite.yml"
    config_file.write_text("branch: docs\npush: true\n", encoding="utf-8")
    config, path = load_config(config_file)
    assert path == config_file
    assert config["branch"] == "docs"
    assert config["push"] is True


@pytest.mark.parametrize("filename", ["missing.yml", "versite.yml"])
def test_explicit_missing_config_fails(tmp_path: Path, monkeypatch, filename: str) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(FileNotFoundError):
        load_config(filename)


def test_cli_overrides_deploy_values() -> None:
    config = apply_cli_overrides(
        DEFAULT_CONFIG,
        branch="pages",
        deploy_prefix="docs",
        remote="upstream",
    )
    assert config["branch"] == "pages"
    assert config["deploy_prefix"] == "docs"
    assert config["remote"] == "upstream"


def test_fetch_is_opt_in_and_preserves_configuration(tmp_path: Path, monkeypatch) -> None:
    from versite.cli import cli

    command = cli.commands["deploy"]

    def runtime_config(args):
        from versite.cli import _load_runtime_config
        with command.make_context("deploy", ["1.0", *args]) as ctx:
            return _load_runtime_config(ctx.params)

    monkeypatch.chdir(tmp_path)
    defaults = runtime_config([])
    assert defaults["fetch"] is False
    assert defaults["push"] is False

    path = tmp_path / "versite.yml"
    path.write_text("fetch: true\npush: false\n")
    configured = runtime_config(["--config-file", str(path)])
    assert configured["fetch"] is True
    assert configured["push"] is False

    explicit = runtime_config(["--config-file", str(path), "--fetch", "--push"])
    assert explicit["fetch"] is True
    assert explicit["push"] is True


@pytest.mark.parametrize("name", ["push", "fetch"])
@pytest.mark.parametrize("configured", [False, True])
@pytest.mark.parametrize("override", [None, False, True])
def test_boolean_cli_options_override_or_inherit_configuration(
    tmp_path: Path, name: str, configured: bool, override: bool | None,
) -> None:
    from versite.cli import _load_runtime_config, cli

    path = tmp_path / "versite.yml"
    path.write_text(f"{name}: {str(configured).lower()}\n")
    args = ["1.0", "--config-file", str(path)]
    if override is not None:
        args += [f"--{name}" if override else f"--no-{name}"]
    command = cli.commands["deploy"]
    with command.make_context("deploy", args) as ctx:
        config = _load_runtime_config(ctx.params)
    assert config[name] is (configured if override is None else override)
