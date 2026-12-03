from __future__ import annotations

import builtins
import io
import json
import os
import shutil
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest

from tests.helpers import commit_file, git, properties, show_file, version_record
from versite.cli import main
from versite.git_utils import branch_worktree as real_branch_worktree


class TestDeploy:
    def test_deploy_site_dir_copies_contents_and_updates_versions(self, git_repo: Path, tmp_path: Path) -> None:
        site_dir = tmp_path / "site"
        site_dir.mkdir()
        (site_dir / "index.html").write_text("2.0", encoding="utf-8")
        (site_dir / "guide").mkdir()
        (site_dir / "guide" / "index.html").write_text("guide", encoding="utf-8")
        (site_dir / "guide" / "reference").mkdir()
        (site_dir / "guide" / "reference" / "index.html").write_text("reference", encoding="utf-8")
        (site_dir / "about.html").write_text("about", encoding="utf-8")

        assert main(["deploy", "2.0", "latest", "--site-dir", str(site_dir), "-b", "gh-pages"]) == 0
        versions = json.loads(show_file(git_repo, "gh-pages", "versions.json"))
        assert any(item["version"] == "2.0" for item in versions)
        assert show_file(git_repo, "gh-pages", "2.0/index.html") == "2.0"
        assert show_file(git_repo, "gh-pages", "2.0/guide/index.html") == "guide"
        assert "../../2.0/guide/" in show_file(git_repo, "gh-pages", "latest/guide/index.html")
        assert "../../../2.0/guide/reference/" in show_file(
            git_repo, "gh-pages", "latest/guide/reference/index.html"
        )
        assert "../2.0/about.html" in show_file(git_repo, "gh-pages", "latest/about.html")

    def test_deploy_requires_site_dir(self, git_repo: Path, capsys) -> None:
        assert main(["deploy", "2.0", "-b", "gh-pages"]) == 1
        captured = capsys.readouterr()
        assert "deploy requires --site-dir" in captured.err

    @pytest.mark.parametrize("prefix", ["", "docs", "products/widget/docs"])
    @pytest.mark.parametrize("existing_homepage", [False, True])
    def test_default_redirects_stay_inside_the_site_root(
        self,
        git_repo: Path, tmp_path: Path, prefix: str, existing_homepage: bool
    ) -> None:
        with real_branch_worktree(git_repo, "gh-pages", ignore_remote_status=True) as worktree:
            if existing_homepage:
                (worktree / "index.html").write_text("Main homepage")
            other_site = worktree / "other"
            other_site.mkdir()
            (other_site / "index.html").write_text("Other site's default")
            subprocess.run(["git", "add", "-A"], cwd=worktree, check=True, capture_output=True)
            subprocess.run(
                ["git", "commit", "-m", "Seed independent homepages"],
                cwd=worktree, check=True, capture_output=True,
            )

        site_dir = tmp_path / "site"
        site_dir.mkdir()
        (site_dir / "index.html").write_text("Version content")
        options = ["--deploy-prefix", prefix]
        assert main(["deploy", "2.0", "latest", "--site-dir", str(site_dir), *options]) == 0

        default_path = str(Path(prefix) / "index.html")
        initial_default = show_file(git_repo, "gh-pages", default_path)
        if not prefix and existing_homepage:
            assert initial_default == "Main homepage"
        else:
            assert 'href="./latest/"' in initial_default

        # Deploying another version preserves the site's existing default.
        assert main(["deploy", "3.0", "--site-dir", str(site_dir), *options]) == 0
        assert show_file(git_repo, "gh-pages", default_path) == initial_default

        # Explicit default changes are relative to this site's own directory.
        assert main(["set-default", "3.0", *options]) == 0
        assert 'href="./3.0/"' in show_file(git_repo, "gh-pages", default_path)
        assert main(["set-default", "latest", *options]) == 0
        assert 'href="./latest/"' in show_file(git_repo, "gh-pages", default_path)
        assert show_file(git_repo, "gh-pages", "other/index.html") == "Other site's default"

        if prefix:
            if existing_homepage:
                assert show_file(git_repo, "gh-pages", "index.html") == "Main homepage"
            else:
                root_index = subprocess.run(
                    ["git", "cat-file", "-e", "gh-pages:index.html"],
                    cwd=git_repo, capture_output=True,
                )
                assert root_index.returncode != 0

    def test_deploy_does_not_require_builder_config(self, git_repo: Path, tmp_path: Path) -> None:
        config = git_repo / "versite.yml"
        config.write_text("branch: gh-pages\nalias_type: redirect\n", encoding="utf-8")
        site_dir = tmp_path / "site"
        site_dir.mkdir()
        (site_dir / "index.html").write_text("3.0", encoding="utf-8")

        assert main(["deploy", "3.0", "--site-dir", str(site_dir), "--config-file", str(config)]) == 0
        assert show_file(git_repo, "gh-pages", "3.0/index.html") == "3.0"

    def test_deploy_stages_site_dir_before_branch_setup(self, git_repo: Path, tmp_path: Path, monkeypatch) -> None:
        site_dir = tmp_path / "site"
        site_dir.mkdir()
        (site_dir / "index.html").write_text("4.0", encoding="utf-8")

        @contextmanager
        def disruptive_branch_worktree(*args, **kwargs):
            shutil.rmtree(site_dir)
            with real_branch_worktree(*args, **kwargs) as worktree:
                yield worktree

        monkeypatch.setattr("versite.commands.branch_worktree", disruptive_branch_worktree)

        assert main(["deploy", "4.0", "--site-dir", str(site_dir), "-b", "gh-pages"]) == 0
        assert show_file(git_repo, "gh-pages", "4.0/index.html") == "4.0"

    def test_deploy_supports_branch_names_with_slashes(self, git_repo: Path, tmp_path: Path) -> None:
        site_dir = tmp_path / "site"
        site_dir.mkdir()
        (site_dir / "index.html").write_text("5.0", encoding="utf-8")

        branch = "ci-test/deploy-site"
        assert main(["deploy", "5.0", "--site-dir", str(site_dir), "-b", branch]) == 0
        assert show_file(git_repo, branch, "5.0/index.html") == "5.0"

    def test_deploy_writes_newest_first_manifest_and_preserves_old_versions(self, git_repo: Path, tmp_path: Path) -> None:
        site_dir = tmp_path / "site"
        site_dir.mkdir()
        (site_dir / "index.html").write_text("Release content")
        for version in ["2.0.0", "dev", "2.2.1"]:
            assert main(["deploy", version, "--site-dir", str(site_dir), "-b", "gh-pages"]) == 0
        versions = json.loads(show_file(git_repo, "gh-pages", "versions.json"))
        assert [item["version"] for item in versions] == ["dev", "2.2.1", "2.0.0", "1.0"]
        assert versions[-1]["aliases"] == ["latest"]
        assert versions[-1]["properties"] == {"channel": "stable"}
        assert show_file(git_repo, "gh-pages", "1.0/index.html") == "<h1>1.0</h1>"

    @pytest.mark.parametrize(
        ("alias_type", "configured_type"),
        [("redirect", "copy"), ("copy", "symlink"), ("symlink", "redirect")],
    )
    def test_deploy_alias_type_overrides_configuration(
        self,
        git_repo: Path, tmp_path: Path, alias_type: str, configured_type: str
    ) -> None:
        config = git_repo / "versite.yml"
        config.write_text(f"alias_type: {configured_type}\n")
        site_dir = tmp_path / "site"
        site_dir.mkdir()
        (site_dir / "index.html").write_text("Version content")

        assert main([
            "deploy", "2.0", "stable", "--site-dir", str(site_dir),
            "--alias-type", alias_type,
        ]) == 0

        with real_branch_worktree(git_repo, "gh-pages", ignore_remote_status=True) as worktree:
            alias_dir = worktree / "stable"
            assert alias_dir.is_symlink() == (alias_type == "symlink")
            if alias_type == "redirect":
                assert 'href="../2.0/"' in (alias_dir / "index.html").read_text()
            else:
                assert (alias_dir / "index.html").read_text() == "Version content"
        assert config.read_text() == f"alias_type: {configured_type}\n"

    @pytest.mark.parametrize("alias_type", ["redirect", "copy", "symlink"])
    @pytest.mark.parametrize("new_aliases", [[], ["preview"]])
    def test_redeploy_refreshes_all_attached_aliases(
        self,
        git_repo: Path, tmp_path: Path, alias_type: str, new_aliases: list[str]
    ) -> None:
        config = git_repo / "versite.yml"
        config.write_text(f"alias_type: {alias_type}\n")
        site_dir = tmp_path / "site"
        site_dir.mkdir()
        (site_dir / "index.html").write_text("Original home")
        (site_dir / "removed.html").write_text("Obsolete page")
        assert main(["deploy", "2.0", "stable", "pinned", "--site-dir", str(site_dir)]) == 0
        previous_default = show_file(git_repo, "gh-pages", "index.html")
        previous_other_alias = show_file(git_repo, "gh-pages", "latest/index.html")

        (site_dir / "index.html").write_text("Updated home")
        (site_dir / "removed.html").unlink()
        (site_dir / "added.html").write_text("New page")
        assert main(["deploy", "2.0", *new_aliases, "--site-dir", str(site_dir)]) == 0

        aliases = {"stable", "pinned", *new_aliases}
        with real_branch_worktree(git_repo, "gh-pages", ignore_remote_status=True) as worktree:
            for alias in aliases:
                alias_dir = worktree / alias
                assert not (alias_dir / "removed.html").exists()
                if alias_type == "redirect":
                    assert "../2.0/" in (alias_dir / "index.html").read_text()
                    assert "../2.0/added.html" in (alias_dir / "added.html").read_text()
                else:
                    assert (alias_dir / "index.html").read_text() == "Updated home"
                    assert (alias_dir / "added.html").read_text() == "New page"
                assert alias_dir.is_symlink() == (alias_type == "symlink")
            manifest = json.loads((worktree / "versions.json").read_text())
            deployed = next(item for item in manifest if item["version"] == "2.0")
            assert set(deployed["aliases"]) == aliases
            previous = next(item for item in manifest if item["version"] == "1.0")
            assert previous["aliases"] == ["latest"]
            assert previous["properties"] == {"channel": "stable"}
            assert (worktree / "1.0/index.html").read_text() == "<h1>1.0</h1>"
            assert (worktree / "latest/index.html").read_text() == previous_other_alias
            assert (worktree / "index.html").read_text() == previous_default

    @pytest.mark.parametrize("quiet", [False, True])
    @pytest.mark.parametrize("first_deployment", [False, True])
    def test_cli_fetch_and_push(
        self,
        git_repo: Path, remote_writer: Path, tmp_path: Path, first_deployment: bool, quiet: bool, capfd,
    ) -> None:
        from versite.cli import main

        if first_deployment:
            git(git_repo, "push", "origin", ":gh-pages")
            git(git_repo, "branch", "-D", "gh-pages")
        else:
            commit_file(remote_writer, "remote.html", "Remote deployment")
            git(remote_writer, "push", "origin", "gh-pages")
        site = tmp_path / "site"
        site.mkdir()
        (site / "index.html").write_text("New version")

        capfd.readouterr()
        flags = ["--quiet"] if quiet else []
        assert main([*flags, "deploy", "2.0", "--site-dir", str(site), "--fetch", "--push"]) == 0
        output = capfd.readouterr()
        if quiet:
            assert output.out == ""
            assert output.err == ""
        remote = git(git_repo, "remote", "get-url", "origin")
        assert git(Path(remote), "show", "gh-pages:2.0/index.html") == "New version"
        if not first_deployment:
            assert git(Path(remote), "show", "gh-pages:remote.html") == "Remote deployment"


class TestDeploymentMetadata:
    @pytest.mark.parametrize("version", ["1.0", "2.0"])
    @pytest.mark.parametrize("title", ["Supported release", ""])
    def test_deploy_content_title_and_properties_in_one_commit_and_push(
        self,
        git_repo: Path, built_site: Path, monkeypatch, version: str, title: str,
    ) -> None:
        previous = git(git_repo, "rev-parse", "gh-pages")
        pushed = []

        def push(*args):
            pushed.append(git(git_repo, "rev-parse", "gh-pages"))
            assert version_record(git_repo, version)["title"] == title
            assert git(git_repo, "show", f"gh-pages:{version}/index.html") == "Updated content"

        monkeypatch.setattr("versite.commands.push_branch", push)
        assert main([
            "deploy", version, "latest", "--site-dir", str(built_site), "--title", title,
            "--prop-set", "hidden=false", "--prop-delete", "old",
            "--prop-set-all", '{"old":true}',
            "--prop-set-string", "channel=stable", "--push",
        ]) == 0

        record = version_record(git_repo, version)
        assert record["title"] == title
        assert record["aliases"] == ["latest"]
        assert record["properties"] == {"hidden": False, "channel": "stable"}
        assert git(git_repo, "rev-list", "--count", f"{previous}..gh-pages") == "1"
        assert pushed == [git(git_repo, "rev-parse", "gh-pages")]
        if version == "2.0":
            assert version_record(git_repo, "1.0")["properties"] == {"channel": "stable"}

    @pytest.mark.parametrize(("options", "expected"), [
        (["--prop-set", "hidden=true"], {"channel": "stable", "hidden": True}),
        (["--prop-set-string", "label=true"], {"channel": "stable", "label": "true"}),
        (["--prop-delete", "channel"], {}),
        (["--prop-set-all", '{"supported":false}'], {"supported": False}),
        (["--prop-delete-all"], None),
    ])
    def test_deploy_property_operations(
        self,
        git_repo: Path, built_site: Path, options: list[str], expected,
    ) -> None:
        assert main(["deploy", "1.0", "--site-dir", str(built_site), *options]) == 0
        assert version_record(git_repo, "1.0")["properties"] == expected

    def test_redeploy_preserves_title_and_properties_without_metadata_flags(
        self,
        git_repo: Path, built_site: Path,
    ) -> None:
        assert main(["retitle", "1.0", "Supported release"]) == 0
        assert main(["props", "1.0", "--set", "hidden=false"]) == 0
        previous = version_record(git_repo, "1.0")

        assert main(["deploy", "1.0", "--site-dir", str(built_site)]) == 0

        assert version_record(git_repo, "1.0") == previous
        assert git(git_repo, "show", "gh-pages:1.0/index.html") == "Updated content"

    def test_deploy_metadata_under_a_prefix(self, git_repo: Path, built_site: Path) -> None:
        original = version_record(git_repo, "1.0")
        assert main([
            "deploy", "2.0", "--site-dir", str(built_site), "--deploy-prefix", "docs",
            "-t", "Documentation 2.0", "--prop-set", 'metadata={"supported":true}',
        ]) == 0
        record = version_record(git_repo, "2.0", "docs")
        assert record["title"] == "Documentation 2.0"
        assert record["properties"] == {"metadata": {"supported": True}}
        assert version_record(git_repo, "1.0") == original

    @pytest.mark.parametrize("options", [
        ["--prop-set", "hidden=invalid-json"],
        ["--prop-set", 'label="a\tb"'],
        ["--prop-set-all", "{invalid}"],
        ["--prop-delete", "channel.missing"],
        ["--prop-set", "hidden=true", "--prop-delete", "channel.missing"],
    ])
    def test_failed_deployment_metadata_changes_nothing_and_does_not_push(
        self,
        git_repo: Path, built_site: Path, monkeypatch, options: list[str],
    ) -> None:
        previous = git(git_repo, "rev-parse", "gh-pages")
        pushed = []
        monkeypatch.setattr("versite.commands.push_branch", lambda *args: pushed.append(args))
        assert main([
            "deploy", "1.0", "--site-dir", str(built_site), "--title", "Invalid update",
            *options, "--push",
        ]) == 1
        assert git(git_repo, "rev-parse", "gh-pages") == previous
        assert git(git_repo, "show", "gh-pages:1.0/index.html") == "<h1>1.0</h1>"
        assert (built_site / "index.html").read_text() == "Updated content"
        assert pushed == []


class TestDeploymentPaths:
    @pytest.mark.parametrize("prefix", ["", "docs"])
    @pytest.mark.parametrize("first,second", [("feature/one", "feature"), ("feature", "feature/one")])
    def test_overlapping_versions_preserve_deployment(
        self,
        git_repo: Path, built_site: Path, prefix: str, first: str, second: str, monkeypatch, capsys,
    ) -> None:
        options = ["--site-dir", str(built_site), "--deploy-prefix", prefix]
        assert main(["deploy", first, *options]) == 0
        original = git(git_repo, "rev-parse", "gh-pages")
        pushes = []
        monkeypatch.setattr("versite.commands.push_branch", lambda *args: pushes.append(args))
        capsys.readouterr()

        assert main(["deploy", second, *options, "--push"]) == 1
        assert "overlaps" in capsys.readouterr().err
        assert git(git_repo, "rev-parse", "gh-pages") == original
        assert git(git_repo, "show", f"gh-pages:{Path(prefix) / first / 'index.html'}") == "Updated content"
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
        self,
        git_repo: Path, built_site: Path, alias_type: str, argv: list[str], monkeypatch, capsys,
    ) -> None:
        assert main([
            "deploy", "feature/one", "stable/one", "--site-dir", str(built_site),
            "--alias-type", alias_type,
        ]) == 0
        original = git(git_repo, "rev-parse", "gh-pages")
        pushes = []
        monkeypatch.setattr("versite.commands.push_branch", lambda *args: pushes.append(args))
        capsys.readouterr()
        options = ["--site-dir", str(built_site)] if argv[0] == "deploy" else []

        assert main([*argv, *options, "--alias-type", alias_type, "--push"]) == 1
        assert "overlaps" in capsys.readouterr().err
        assert git(git_repo, "rev-parse", "gh-pages") == original
        assert pushes == []

    @pytest.mark.parametrize("alias_type", ["redirect", "copy", "symlink"])
    def test_sibling_versions_and_aliases_can_be_deployed(
        self,
        git_repo: Path, built_site: Path, alias_type: str,
    ) -> None:
        for name in ["one", "two"]:
            assert main([
                "deploy", f"feature/{name}", f"stable/{name}", "--site-dir", str(built_site),
                "--alias-type", alias_type,
            ]) == 0
        for name in ["one", "two"]:
            assert git(git_repo, "show", f"gh-pages:feature/{name}/index.html") == "Updated content"
            assert main(["list", f"stable/{name}", "--json"]) == 0

    @pytest.mark.parametrize("alias_type", ["redirect", "copy", "symlink"])
    def test_deployment_cannot_replace_an_existing_alias(
        self,
        git_repo: Path, built_site: Path, alias_type: str, monkeypatch, capsys,
    ) -> None:
        assert main([
            "deploy", "1.0", "latest", "--site-dir", str(built_site), "--alias-type", alias_type,
        ]) == 0
        original = git(git_repo, "rev-parse", "gh-pages")
        pushes = []
        monkeypatch.setattr("versite.commands.push_branch", lambda *args: pushes.append(args))
        (built_site / "index.html").write_text("New latest version")
        capsys.readouterr()

        assert main(["deploy", "latest", "--site-dir", str(built_site), "--push"]) == 1
        error = capsys.readouterr().err
        assert "'latest' is already an alias of '1.0'" in error
        assert "delete the alias" in error
        assert git(git_repo, "rev-parse", "gh-pages") == original
        assert pushes == []

        assert main(["delete", "latest"]) == 0
        assert main(["deploy", "latest", "--site-dir", str(built_site)]) == 0
        assert git(git_repo, "show", "gh-pages:latest/index.html") == "New latest version"
        assert git(git_repo, "show", "gh-pages:1.0/index.html") == "Updated content"


    def test_unsafe_imported_identifier_cannot_delete_external_files(
        self, git_repo: Path, tmp_path: Path, capsys,
    ) -> None:
        outside = tmp_path / "outside"
        outside.mkdir()
        sentinel = outside / "keep.txt"
        sentinel.write_text("Keep this file")
        with real_branch_worktree(git_repo, "gh-pages") as worktree:
            manifest = worktree / "versions.json"
            records = json.loads(manifest.read_text())
            records.append({"version": str(outside), "aliases": []})
            manifest.write_text(json.dumps(records))
            git(worktree, "add", "versions.json")
            git(worktree, "commit", "-m", "Import unsafe identifier")
        previous = git(git_repo, "rev-parse", "gh-pages")
        capsys.readouterr()

        assert main(["delete", str(outside)]) == 1
        assert "unsafe identifier path" in capsys.readouterr().err
        assert sentinel.read_text() == "Keep this file"
        assert git(git_repo, "rev-parse", "gh-pages") == previous


class TestAlias:
    @pytest.mark.parametrize("alias_type", ["redirect", "copy", "symlink"])
    @pytest.mark.parametrize("identifier", ["1.0", "latest"])
    def test_self_alias_is_a_no_op(self, git_repo: Path, monkeypatch, alias_type: str, identifier: str) -> None:
        original = git(git_repo, "rev-parse", "gh-pages")
        pushes = []
        monkeypatch.setattr("versite.commands.push_branch", lambda *args: pushes.append(args))

        assert main([
            "alias", identifier, "1.0", "--alias-type", alias_type,
            "--allow-empty", "--push",
        ]) == 0

        assert git(git_repo, "rev-parse", "gh-pages") == original
        assert git(git_repo, "show", "gh-pages:1.0/index.html") == "<h1>1.0</h1>"
        assert pushes == []

    @pytest.mark.parametrize("alias_type", ["redirect", "copy", "symlink"])
    def test_self_alias_does_not_prevent_other_aliases(
        self,
        git_repo: Path, monkeypatch, alias_type: str,
    ) -> None:
        original = git(git_repo, "rev-parse", "gh-pages")
        pushes = []
        monkeypatch.setattr("versite.commands.push_branch", lambda *args: pushes.append(args))

        assert main([
            "alias", "latest", "1.0", "stable", "--alias-type", alias_type, "--push",
        ]) == 0

        assert git(git_repo, "show", "gh-pages:1.0/index.html") == "<h1>1.0</h1>"
        manifest = json.loads(git(git_repo, "show", "gh-pages:versions.json"))
        assert manifest[0]["aliases"] == ["latest", "stable"]
        assert git(git_repo, "rev-list", "--count", f"{original}..gh-pages") == "1"
        assert len(pushes) == 1
        if alias_type == "symlink":
            assert git(git_repo, "ls-tree", "gh-pages", "stable").startswith("120000")
            assert git(git_repo, "show", "gh-pages:stable") == "1.0"
        else:
            content = git(git_repo, "show", "gh-pages:stable/index.html")
            if alias_type == "copy":
                assert content == "<h1>1.0</h1>"
            else:
                assert 'href="../1.0/"' in content


class TestProperties:
    @pytest.mark.parametrize("operation", ["set", "set-all"])
    def test_set_json_values(self, git_repo: Path, operation: str) -> None:
        value = {"hidden": True, "tags": ["stable", "supported"], "count": 2, "url": None}
        raw = json.dumps(value)
        options = ["--set-all", raw] if operation == "set-all" else ["--set", f"metadata={raw}"]

        assert main(["props", "latest", *options]) == 0

        expected = value if operation == "set-all" else {"channel": "stable", "metadata": value}
        assert properties(git_repo) == expected

    @pytest.mark.parametrize("source", ["file", "environment"])
    def test_shell_can_supply_json_from_files_or_ci_variables(self, git_repo: Path, source: str) -> None:
        source_root = str(Path(__file__).resolve().parents[1])
        value = {"hidden": False, "channel": "ci"}
        settings = git_repo / "property settings.json"
        settings.write_text(json.dumps(value))
        env = {
            **os.environ,
            "PYTHONPATH": os.pathsep.join([source_root, os.environ.get("PYTHONPATH", "")]),
            "PROPERTIES_JSON": json.dumps(value),
        }
        command = '"$1" -m versite.cli props 1.0 --set-all '
        command += '"$(cat "$2")"' if source == "file" else '"$PROPERTIES_JSON"'
        result = subprocess.run(
            ["bash", "-c", command, "versite-shell-test", sys.executable, str(settings)],
            cwd=git_repo, env=env, capture_output=True, text=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert properties(git_repo) == value

    @pytest.mark.parametrize("reverse", [False, True])
    def test_property_edits_are_grouped_with_one_commit_and_push(self, git_repo: Path, monkeypatch, reverse: bool) -> None:
        previous = git(git_repo, "rev-parse", "gh-pages")
        pushes = []
        monkeypatch.setattr("versite.commands.push_branch", lambda *args: pushes.append(args))

        edits = [
            ["--set-all", '{"old": true}'], ["--delete", "old"],
            ["--set", "hidden=false"], ["--set-string", "label=true"],
        ]
        if reverse:
            edits.reverse()
        assert main(["props", "1.0", *[arg for edit in edits for arg in edit], "--push"]) == 0

        assert properties(git_repo) == {"hidden": False, "label": "true"}
        assert git(git_repo, "rev-list", "--count", f"{previous}..gh-pages") == "1"
        assert len(pushes) == 1

    @pytest.mark.parametrize("value", [
        " true ", "@settings.json", "-", "null", "001", "a\tb", "\tleading", "trailing\t",
    ])
    def test_set_string_preserves_literal_values(self, git_repo: Path, value: str) -> None:
        assert main(["props", "1.0", "--set-string", f"label={value}"]) == 0
        assert properties(git_repo)["label"] == value

    def test_metadata_property_edits_and_reads(self, git_repo: Path, capsys) -> None:
        assert main(["props", "1.0", "--set", 'metadata={"hidden":true}']) == 0
        assert main(["props", "1.0", "--set-string", "label=stable"]) == 0
        assert main(["props", "1.0", "--delete", "channel"]) == 0
        assert properties(git_repo) == {"metadata": {"hidden": True}, "label": "stable"}
        capsys.readouterr()
        previous = git(git_repo, "rev-parse", "gh-pages")
        assert main(["props", "latest", "metadata.hidden", "--json"]) == 0
        assert json.loads(capsys.readouterr().out) is True
        assert git(git_repo, "rev-parse", "gh-pages") == previous

    def test_delete_flag_handles_property_names_ending_in_a_dash(self, git_repo: Path) -> None:
        assert main(["props", "1.0", "--set", "old-=true"]) == 0
        assert main(["props", "1.0", "old-", "--json"]) == 0
        assert properties(git_repo)["old-"] is True
        assert main(["props", "1.0", "--delete", "old-"]) == 0
        assert properties(git_repo) == {"channel": "stable"}

    @pytest.mark.parametrize("options", [
        ["--set", "hidden=not-json"],
        ["--set", 'label="a\tb"'],
        ["--set", "broken..path=true"],
        ["--set", "missing-assignment"],
        ["--set-all", "{broken}"],
        ["--set-all", "{invalid}"],
        ["--set", '["key"]trailing=true'],
        ["--set-all", "@missing.json"],
        ["--set-all", "@invalid.json"],
        ["--set", "hidden=true", "--delete", "channel.missing"],
        ["--delete", "[head]"],
        ["channel", "--set", "hidden=true"],
        ["hidden=true"],
        ["channel=stable"],
        ["metadata.hidden=true"],
        ["channel..missing"],
        ["metadata=not-json"],
        ['metadata={"hidden":true}'],
        ["metadata=@invalid.json"],
        ["metadata=-"],
    ])
    def test_invalid_property_edits_leave_deployed_metadata_unchanged(
        self,
        git_repo: Path, options: list[str], capsys,
    ) -> None:
        (git_repo / "invalid.json").write_text("not json")
        previous = git(git_repo, "rev-parse", "gh-pages")
        assert main(["props", "1.0", *options]) == 1
        assert "versite:" in capsys.readouterr().err
        assert git(git_repo, "rev-parse", "gh-pages") == previous
        assert properties(git_repo) == {"channel": "stable"}

    @pytest.mark.parametrize("options", [
        ["--set-all", "@properties.json"],
        ["--set", "metadata=@properties.json"],
        ["--set-all", "-"],
        ["--set", "metadata=-"],
    ])
    def test_property_values_do_not_read_files_or_stdin(
        self,
        git_repo: Path, monkeypatch, options: list[str],
    ) -> None:
        (git_repo / "properties.json").write_text('{"hidden": true}')
        monkeypatch.setattr(sys, "stdin", io.StringIO('{"hidden": true}'))
        previous = git(git_repo, "rev-parse", "gh-pages")
        assert main(["props", "1.0", *options]) == 1
        assert git(git_repo, "rev-parse", "gh-pages") == previous
        assert properties(git_repo) == {"channel": "stable"}

    @pytest.mark.parametrize("value", [
        None, False, True, 0, 2.5, "", "stable", [], ["stable", {"supported": True}], {},
    ])
    @pytest.mark.parametrize("command", ["props", "deploy"])
    def test_all_json_property_roots_survive_save_reload_and_metadata_updates(
        self,
        git_repo: Path, tmp_path: Path, value, command: str,
    ) -> None:
        if command == "deploy":
            site = tmp_path / "site"
            site.mkdir()
            (site / "index.html").write_text("New content")
            args = ["deploy", "1.0", "--site-dir", str(site), "--prop-set-all", json.dumps(value)]
        else:
            args = ["props", "1.0", "--set-all", json.dumps(value)]
        assert main(args) == 0
        assert main(["retitle", "1.0", "Supported release"]) == 0
        actual = properties(git_repo)
        assert actual == value
        assert type(actual) is type(value)

    def test_quoted_paths_and_list_insertion_work_in_cli_and_deployment(self, git_repo: Path, tmp_path: Path):
        assert main([
            "props", "1.0", "--set-all", "null", "--set", 'release["support.status"]=true',
            "--set-string", '["key=value"]=stable',
            "--set", 'links[tail]={"url":"/guide/"}', "--set", 'links[head]="/start/"',
        ]) == 0
        assert properties(git_repo) == {
            "release": {"support.status": True}, "key=value": "stable",
            "links": ["/start/", {"url": "/guide/"}],
        }
        site = tmp_path / "site"
        site.mkdir()
        (site / "index.html").write_text("Updated documentation")
        assert main([
            "deploy", "1.0", "--site-dir", str(site),
            "--prop-set", 'links[tail]="/api/"', "--prop-delete", 'release["support.status"]',
        ]) == 0
        assert properties(git_repo) == {
            "release": {}, "key=value": "stable", "links": ["/start/", {"url": "/guide/"}, "/api/"],
        }

    @pytest.mark.parametrize("key", ["key=value", "key\tvalue"])
    def test_quoted_keys_can_be_read_as_properties(self, git_repo: Path, capsys, key: str):
        assert main(["props", "1.0", "--set", f'["{key}"]=true']) == 0
        capsys.readouterr()
        assert main(["props", "1.0", f'["{key}"]', "--json"]) == 0
        assert json.loads(capsys.readouterr().out) is True

    def test_root_arrays_support_numeric_edits_and_insertion(self, git_repo: Path):
        assert main([
            "props", "1.0", "--set-all", '[{"channel":"stable"}]',
            "--set-string", "[0].channel=lts", "--set", '[tail]="next"',
        ]) == 0
        assert properties(git_repo) == [{"channel": "lts"}, "next"]
        assert main(["props", "1.0", "--delete", "[-1]"]) == 0
        assert properties(git_repo) == [{"channel": "lts"}]

    def test_clear_all_properties_stores_null_and_new_fields_can_be_created(self, git_repo: Path):
        assert main(["props", "1.0", "--delete-all"]) == 0
        assert properties(git_repo) is None
        assert main(["props", "1.0", "--set", "hidden=true"]) == 0
        assert properties(git_repo) == {"hidden": True}

    def test_missing_properties_read_as_null_and_deletion_is_a_no_op(self, git_repo: Path, capsys):
        # Normalize the imported manifest before checking for an unchanged commit.
        assert main(["props", "1.0", "--set-string", "channel=stable"]) == 0
        capsys.readouterr()
        previous = git(git_repo, "rev-parse", "gh-pages")
        assert main(["props", "1.0", "missing.nested", "--json"]) == 0
        assert json.loads(capsys.readouterr().out) is None
        assert main(["props", "1.0", "--delete", "missing"]) == 0
        assert git(git_repo, "rev-parse", "gh-pages") == previous

    @pytest.mark.parametrize("command", ["props", "deploy"])
    @pytest.mark.parametrize("edits", [
        ["--set-all", "{}", "--delete-all"],
        ["--set-all", "{}", "--set-all", "null"],
        ["--delete-all", "--delete-all"],
        ["--set", "channel=1", "--set-string", "channel=stable"],
        ["--set", "channel=1", "--set", '["channel"]=2'],
        ["--delete", "channel", "--set", 'channel="stable"'],
        ["--set", "={}", "--delete-all"],
    ])
    def test_conflicting_property_edits_do_not_commit_or_push(
        self,
        git_repo: Path, tmp_path: Path, monkeypatch, capsys, command: str, edits: list[str],
    ) -> None:
        previous = git(git_repo, "rev-parse", "gh-pages")
        pushes = []
        monkeypatch.setattr("versite.commands.push_branch", lambda *args: pushes.append(args))
        if command == "deploy":
            site = tmp_path / "site"
            site.mkdir()
            (site / "index.html").write_text("New site")
            args = ["deploy", "1.0", "--site-dir", str(site)]
            edits = [arg.replace("--", "--prop-", 1) if arg.startswith("--") else arg for arg in edits]
        else:
            args = ["props", "1.0"]
        assert main([*args, *edits, "--push"]) == 1
        assert "once per command" in capsys.readouterr().err
        assert git(git_repo, "rev-parse", "gh-pages") == previous
        assert pushes == []


class TestSetDefault:
    def test_set_default_replaces_root_symlink_and_preserves_version(self, git_repo: Path) -> None:
        with real_branch_worktree(git_repo, "gh-pages") as worktree:
            (worktree / "index.html").symlink_to("1.0/index.html")
            git(worktree, "add", "index.html")
            git(worktree, "commit", "-m", "Link the root homepage to version 1.0")
        original = show_file(git_repo, "gh-pages", "1.0/index.html")

        assert main(["set-default", "latest"]) == 0

        assert 'href="./latest/"' in show_file(git_repo, "gh-pages", "index.html")
        assert git(git_repo, "ls-tree", "gh-pages", "index.html").startswith("100644 blob ")
        assert show_file(git_repo, "gh-pages", "1.0/index.html") == original

    @pytest.mark.parametrize("prefix", ["", "docs", "products/widget/docs"])
    @pytest.mark.parametrize("identifier", ["2.0", "upcoming"])
    def test_configure_default_before_deploying_target(
        self,
        git_repo: Path, tmp_path: Path, prefix: str, identifier: str,
    ) -> None:
        options = ["--deploy-prefix", prefix]
        previous = git(git_repo, "rev-parse", "gh-pages")
        manifest = git(git_repo, "show", "gh-pages:versions.json")
        assert main(["set-default", identifier, *options]) == 1
        assert git(git_repo, "rev-parse", "gh-pages") == previous

        assert main(["set-default", identifier, "--allow-undefined", *options]) == 0
        default_path = str(Path(prefix) / "index.html")
        redirect = git(git_repo, "show", f"gh-pages:{default_path}")
        assert f'href="./{identifier}/"' in redirect
        assert git(git_repo, "show", "gh-pages:versions.json") == manifest
        paths = git(git_repo, "ls-tree", "--name-only", "-r", "gh-pages").splitlines()
        assert str(Path(prefix) / identifier / "index.html") not in paths
        if prefix:
            assert "index.html" not in paths
            assert str(Path(prefix) / "versions.json") not in paths

        site = tmp_path / "site"
        site.mkdir()
        (site / "index.html").write_text("Published version")
        aliases = [identifier] if identifier == "upcoming" else []
        assert main(["deploy", "2.0", *aliases, "--site-dir", str(site), *options]) == 0
        assert git(git_repo, "show", f"gh-pages:{default_path}") == redirect
        version_path = str(Path(prefix) / "2.0/index.html")
        assert git(git_repo, "show", f"gh-pages:{version_path}") == "Published version"
        if aliases:
            alias_path = str(Path(prefix) / identifier / "index.html")
            assert 'href="../2.0/"' in git(git_repo, "show", f"gh-pages:{alias_path}")

    def test_allow_undefined_can_initialize_a_deployment_branch(self, git_repo: Path) -> None:
        assert main([
            "set-default", "latest", "--allow-undefined", "--branch", "docs/new",
            "--deploy-prefix", "docs",
        ]) == 0
        assert git(git_repo, "ls-tree", "--name-only", "-r", "docs/new") == "docs/index.html"
        assert 'href="./latest/"' in git(git_repo, "show", "docs/new:docs/index.html")

    @pytest.mark.parametrize("identifier", ["", ".", "./", "../outside", "release/../outside", "/outside"])
    def test_allow_undefined_still_rejects_unsafe_identifiers(
        self,
        git_repo: Path, identifier: str,
    ) -> None:
        previous = git(git_repo, "rev-parse", "gh-pages")
        assert main(["set-default", identifier, "--allow-undefined"]) == 1
        assert git(git_repo, "rev-parse", "gh-pages") == previous


class TestServe:
    @pytest.mark.parametrize("fetch", [False, True])
    def test_serve_keeps_local_state_unless_fetch_is_requested(
        self,
        git_repo: Path, remote_writer: Path, monkeypatch, fetch: bool,
    ) -> None:
        from versite.cli import main

        commit_file(remote_writer, "remote.html", "New deployment")
        git(remote_writer, "push", "origin", "gh-pages")
        git(git_repo, "fetch", "origin")
        original = git(git_repo, "rev-parse", "gh-pages")
        previews = []

        def preview(directory, **kwargs):
            previews.append((directory / "remote.html").exists())

        monkeypatch.setattr("versite.commands.serve_directory", preview)
        assert main(["serve", *(["--fetch"] if fetch else [])]) == 0
        assert previews == [fetch]
        expected = git(remote_writer, "rev-parse", "HEAD") if fetch else original
        assert git(git_repo, "rev-parse", "gh-pages") == expected
        assert git(git_repo, "branch", "--show-current") == "main"


class TestDelete:
    def test_delete_unknown_version_fails_without_changes(self, git_repo: Path, capsys) -> None:
        previous = git(git_repo, "rev-parse", "gh-pages")

        assert main(["delete", "missing"]) == 1

        assert "unknown version or alias: missing" in capsys.readouterr().err
        assert git(git_repo, "rev-parse", "gh-pages") == previous

    def test_delete_all_succeeds_when_already_empty(self, git_repo: Path, capsys) -> None:
        assert main(["delete", "--all"]) == 0
        previous = git(git_repo, "rev-parse", "gh-pages")
        capsys.readouterr()

        assert main(["delete", "--all"]) == 0

        assert capsys.readouterr().err == ""
        assert git(git_repo, "rev-parse", "gh-pages") == previous
        assert json.loads(show_file(git_repo, "gh-pages", "versions.json")) == []


class TestPublishing:
    @pytest.mark.parametrize("configured_push", [False, True])
    @pytest.mark.parametrize("argv", [
        ["deploy", "2.0"],
        ["alias", "1.0", "stable"],
        ["retitle", "1.0", "Supported release"],
        ["props", "1.0", "--set", "hidden=false"],
        ["set-default", "latest"],
        ["delete", "--all"],
    ], ids=["deploy", "alias", "retitle", "props", "set-default", "delete"])
    def test_unchanged_mutation_publishes_pending_commits(
        self, git_repo: Path, built_site: Path, remote_writer: Path,
        argv: list[str], configured_push: bool,
    ) -> None:
        args = [*argv]
        if args[0] == "deploy":
            args += ["--site-dir", str(built_site)]
        remote = Path(git(git_repo, "remote", "get-url", "origin"))
        published = git(remote, "rev-parse", "gh-pages")
        assert main(args) == 0
        pending = git(git_repo, "rev-parse", "gh-pages")
        assert pending != published
        assert git(remote, "rev-parse", "gh-pages") == published

        if configured_push:
            (git_repo / "versite.yml").write_text("push: true\n")
        else:
            args += ["--push"]
        assert main(args) == 0
        assert git(git_repo, "rev-parse", "gh-pages") == pending
        assert git(remote, "rev-parse", "gh-pages") == pending

    def test_failed_push_can_be_retried_without_another_commit(
        self, git_repo: Path, built_site: Path, remote_writer: Path, tmp_path: Path,
    ) -> None:
        remote = Path(git(git_repo, "remote", "get-url", "origin"))
        published = git(remote, "rev-parse", "gh-pages")
        git(git_repo, "remote", "set-url", "origin", str(tmp_path / "missing.git"))
        args = ["deploy", "2.0", "--site-dir", str(built_site), "--push"]

        assert main(args) == 1
        pending = git(git_repo, "rev-parse", "gh-pages")
        assert pending != published
        assert git(remote, "rev-parse", "gh-pages") == published
        # Another failure must still be reported when there is nothing new to commit.
        assert main(args) == 1
        assert git(git_repo, "rev-parse", "gh-pages") == pending

        git(git_repo, "remote", "set-url", "origin", str(remote))
        assert main(args) == 0
        assert git(git_repo, "rev-parse", "gh-pages") == pending
        assert git(remote, "rev-parse", "gh-pages") == pending


class TestBuilderIndependence:
    def test_non_build_commands_do_not_import_mkdocs(self, git_repo: Path, monkeypatch) -> None:
        original_import = builtins.__import__

        def guarded_import(name, globals=None, locals=None, fromlist=(), level=0):
            if name.startswith("mkdocs"):
                raise AssertionError("mkdocs should not be imported")
            return original_import(name, globals, locals, fromlist, level)

        monkeypatch.setattr(builtins, "__import__", guarded_import)
        commands = [
            ["list"],
            ["delete", "latest"],
            ["alias", "1.0", "stable"],
            ["retitle", "1.0", "One"],
            ["props", "1.0"],
            ["props", "1.0", "--set-string", "meta.channel=beta"],
            ["set-default", "1.0"],
        ]
        monkeypatch.setattr("versite.commands.serve_directory", lambda *args, **kwargs: None)
        for argv in commands:
            assert main([*argv, "-b", "gh-pages", "--ignore-remote-status"]) == 0
        assert main(["serve", "-b", "gh-pages", "--ignore-remote-status"]) == 0

    def test_non_build_commands_do_not_run_builder_commands(self, git_repo: Path, monkeypatch) -> None:
        original_run = subprocess.run

        def guarded_run(command, *args, **kwargs):
            if isinstance(command, list) and command and command[0] in {"mkdocs", "bundle", "jekyll", "npm"}:
                raise AssertionError("builder command should not run")
            return original_run(command, *args, **kwargs)

        monkeypatch.setattr(subprocess, "run", guarded_run)
        monkeypatch.setattr("versite.commands.serve_directory", lambda *args, **kwargs: None)
        assert main(["list", "-b", "gh-pages", "--ignore-remote-status"]) == 0
        assert main(["delete", "latest", "-b", "gh-pages", "--ignore-remote-status"]) == 0
        assert main(["retitle", "1.0", "One", "-b", "gh-pages", "--ignore-remote-status"]) == 0
        assert main(["props", "1.0", "channel", "-b", "gh-pages", "--ignore-remote-status"]) == 0
        assert main(["set-default", "1.0", "-b", "gh-pages", "--ignore-remote-status"]) == 0
        assert main(["serve", "-b", "gh-pages", "--ignore-remote-status"]) == 0
