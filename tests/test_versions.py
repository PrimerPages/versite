from __future__ import annotations

import json
from pathlib import Path

import pytest

from versite.versions import VersionRecord, VersionStore


def test_upsert_and_alias_reassignment() -> None:
    store = VersionStore()
    store.upsert("1.0", aliases=["latest"])
    store.upsert("2.0", aliases=["latest", "stable"])
    first = store.get("1.0")
    second = store.get("2.0")
    assert first.aliases == []
    assert second.aliases == ["latest", "stable"]


def test_delete_version_and_alias() -> None:
    store = VersionStore()
    store.upsert("1.0", aliases=["latest"])
    version, aliases = store.delete_identifier("latest")
    assert version is None
    assert aliases == ["latest"]
    version, aliases = store.delete_identifier("1.0")
    assert version == "1.0"
    assert aliases == []


def test_properties_round_trip() -> None:
    store = VersionStore()
    store.upsert("1.0")
    store.set_property("1.0", "meta.channel", "stable")
    assert store.get_property("1.0", "meta.channel") == "stable"
    store.delete_property("1.0", "meta.channel")
    assert store.get_properties("1.0") == {"meta": {}}


def test_versions_are_newest_first_with_dev_pinned() -> None:
    versions = ["v2.0.0", "v1.0.0", "v2.2.0", "v2.2.1", "v2.9.0", "dev", "v2.10.0", "v10.0.0"]
    store = VersionStore([VersionRecord(version=item, title=item) for item in versions])
    assert [item["version"] for item in store.as_list()] == [
        "dev", "v10.0.0", "v2.10.0", "v2.9.0", "v2.2.1", "v2.2.0", "v2.0.0", "v1.0.0"
    ]


def test_loose_release_formats_and_prereleases() -> None:
    versions = ["1.0b1", "1.0rc1", "1.0", "1.0a1", "0.9", "2.1", "2.0"]
    store = VersionStore([VersionRecord(version=item, title=item) for item in versions])
    assert [item["version"] for item in store.as_list()] == [
        "2.1", "2.0", "1.0", "1.0rc1", "1.0b1", "1.0a1", "0.9"
    ]


def test_mixed_prefixes_follow_mike_comparison() -> None:
    versions = ["v2.9.0", "2.10.0", "v2.10.0", "2.9.0"]
    store = VersionStore([VersionRecord(version=item, title=item) for item in versions])
    assert [item["version"] for item in store.as_list()] == [
        "2.10.0", "2.9.0", "v2.10.0", "v2.9.0"
    ]


def test_development_versions_precede_numbered_releases() -> None:
    store = VersionStore()
    for version in ["feature/search", "v2.2.1", "nightly", "dev", "devel", "10"]:
        store.upsert(version)
    assert [item["version"] for item in store.as_list()] == [
        "nightly", "feature/search", "devel", "dev", "10", "v2.2.1"
    ]


def test_save_sorts_existing_manifest_without_losing_metadata(tmp_path: Path) -> None:
    path = tmp_path / "versions.json"
    original = [
        {"version": "v2.0.0", "title": "Old release", "aliases": [], "properties": {"channel": "stable"}},
        {"version": "dev", "title": "Development", "aliases": [], "properties": {}},
        {"version": "v2.2.1", "title": "Current release", "aliases": ["latest"], "properties": {"custom": [1, 2]}},
    ]
    path.write_text(json.dumps(original))
    store = VersionStore.load(path)
    store.save(path)
    saved = json.loads(path.read_text())
    assert saved == [original[1], original[2], original[0]]
    assert VersionStore.load(path).as_list() == saved


@pytest.mark.parametrize("version,aliases", [
    ("feature", []),
    ("feature/one/next", []),
    ("stable", []),
    ("stable/one/next", []),
    ("2.0", ["feature"]),
    ("2.0", ["feature/one/next"]),
    ("2.0", ["stable"]),
    ("2.0", ["stable/one/next"]),
    ("2.0", ["preview", "preview/current"]),
    ("2.0", ["2.0/latest"]),
    ("feature/one", ["feature"]),
    ("feature/one", ["feature/./one"]),
])
def test_overlapping_paths_are_rejected_before_metadata_changes(version, aliases) -> None:
    store = VersionStore()
    store.upsert("feature/one", title="Original title", aliases=["stable/one"])
    before = store.as_list()

    with pytest.raises(ValueError, match="overlaps"):
        store.upsert(version, title="Changed title", aliases=aliases)

    assert store.as_list() == before


def test_sibling_paths_can_be_deployed_and_aliases_reassigned() -> None:
    store = VersionStore()
    store.upsert("feature/one", aliases=["stable/one"])
    store.upsert("feature/two", aliases=["stable/two"])
    store.upsert("feature/one", aliases=["stable/two"])
    assert store.get("feature/one").aliases == ["stable/one", "stable/two"]
    assert store.get("feature/two").aliases == []


def test_version_name_cannot_reuse_an_alias_until_it_is_deleted() -> None:
    store = VersionStore()
    store.upsert("1.0", aliases=["latest", "stable"])
    before = store.as_list()
    with pytest.raises(ValueError, match="already an alias.*delete the alias"):
        store.upsert("latest", title="New version", aliases=["stable"])
    assert store.as_list() == before

    store.delete_identifier("latest")
    record = store.upsert("latest", title="New version")
    assert record.version == "latest"
    assert store.get("1.0").aliases == ["stable"]


@pytest.mark.parametrize("version,aliases", [("", []), (".", []), ("2.0", ["../outside"])])
def test_unsafe_identifiers_do_not_change_metadata(version: str, aliases: list[str]) -> None:
    store = VersionStore()
    store.upsert("1.0", aliases=["latest"])
    before = store.as_list()
    with pytest.raises(ValueError, match="unsafe identifier path"):
        store.upsert(version, aliases=aliases)
    assert store.as_list() == before


class TestIdentifierValidation:
    @pytest.mark.parametrize("identifier", [
        "1.0", "v2.0", "latest", "feature/search", "feature/./search", "./release", "release/",
    ])
    def test_valid_identifiers_return_relative_paths(self, identifier: str) -> None:
        assert VersionStore().validate_identifier(identifier) == Path(identifier)

    @pytest.mark.parametrize("require_exists", [False, True])
    @pytest.mark.parametrize("identifier", [
        "", ".", "./", "..", "../outside", "release/../outside", "/outside",
    ])
    def test_unsafe_identifiers_are_always_rejected(self, identifier: str, require_exists: bool) -> None:
        with pytest.raises(ValueError, match="unsafe identifier path"):
            VersionStore().validate_identifier(identifier, require_exists=require_exists)

    @pytest.mark.parametrize("require_exists", [False, True])
    @pytest.mark.parametrize("identifier", ["1.0", "latest", "upcoming"])
    def test_existence_is_optional(self, identifier: str, require_exists: bool) -> None:
        store = VersionStore()
        store.upsert("1.0", aliases=["latest"])
        before = store.as_list()
        if require_exists and identifier == "upcoming":
            with pytest.raises(KeyError, match="unknown version or alias"):
                store.validate_identifier(identifier, require_exists=True)
        else:
            assert store.validate_identifier(identifier, require_exists=require_exists) == Path(identifier)
        assert store.as_list() == before

    @pytest.mark.parametrize("field", ["version", "alias"])
    @pytest.mark.parametrize("identifier", ["..", "../outside", "/outside", "."])
    def test_imported_identifiers_are_validated(self, tmp_path: Path, field: str, identifier: str) -> None:
        manifest = tmp_path / "versions.json"
        record = {"version": "1.0", "aliases": ["latest"]}
        if field == "version":
            record["version"] = identifier
        else:
            record["aliases"] = [identifier]
        manifest.write_text(json.dumps([record]))
        with pytest.raises(ValueError, match="unsafe identifier path"):
            VersionStore.load(manifest)
