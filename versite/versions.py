from __future__ import annotations

import json
import re
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from inversion.loose import Version

from versite.jsonpath import PropertyPath, delete_path, get_path, set_path


@dataclass
class VersionRecord:
    version: str
    title: str
    aliases: list[str] = field(default_factory=list)
    properties: Any = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VersionRecord":
        return cls(
            version=data["version"],
            title=data.get("title", data["version"]),
            aliases=list(data.get("aliases", [])),
            properties=deepcopy(data.get("properties", {})),
        )


def _version_sort_key(record: VersionRecord) -> tuple[int, Version]:
    # Match mike: development identifiers sort above numbered releases.
    return (0 if re.match(r"v?\d", record.version) else 1, Version(record.version))


class VersionStore:
    def __init__(self, records: list[VersionRecord] | None = None) -> None:
        self.records = records or []
        for record in self.records:
            for identifier in [record.version, *record.aliases]:
                self.validate_identifier(identifier)

    @classmethod
    def load(cls, path: Path) -> "VersionStore":
        if not path.exists():
            return cls([])
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls([VersionRecord.from_dict(item) for item in data])

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = self.as_list()
        path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def as_list(self) -> list[dict[str, Any]]:
        return [asdict(record) for record in sorted(self.records, key=_version_sort_key, reverse=True)]

    def find(self, identifier: str) -> VersionRecord | None:
        for record in self.records:
            if record.version == identifier or identifier in record.aliases:
                return record
        return None

    def get(self, identifier: str) -> VersionRecord:
        record = self.find(identifier)
        if record is None:
            raise KeyError(f"unknown version or alias: {identifier}")
        return record

    def validate_identifier(self, identifier: str, *, require_exists: bool = False) -> Path:
        """Validate path safety and optionally require a registered version or alias."""
        path = Path(identifier)
        if not path.parts or path.is_absolute() or ".." in path.parts:
            raise ValueError(f"unsafe identifier path: {identifier!r}")
        if require_exists:
            self.get(identifier)
        return path

    def remove_alias_globally(self, alias: str) -> None:
        for record in self.records:
            if alias in record.aliases:
                record.aliases = [item for item in record.aliases if item != alias]

    def _validate_paths(self, version: str, aliases: list[str]) -> None:
        candidates = list(dict.fromkeys([version, *aliases]))
        existing = [name for record in self.records for name in [record.version, *record.aliases]]
        identifiers = list(dict.fromkeys([*existing, *candidates]))
        for candidate in candidates:
            path = self.validate_identifier(candidate)
            for identifier in identifiers:
                if identifier == candidate:
                    continue
                other = Path(identifier)
                if path == other or path in other.parents or other in path.parents:
                    raise ValueError(f"deployment path {candidate!r} overlaps {identifier!r}")

    def upsert(self, version: str, title: str | None = None, aliases: list[str] | None = None) -> VersionRecord:
        alias_owner = next((item for item in self.records if version in item.aliases), None)
        if alias_owner is not None:
            raise ValueError(
                f"version name {version!r} is already an alias of {alias_owner.version!r}; "
                "delete the alias before deploying it as a version"
            )
        self._validate_paths(version, aliases or [])
        record = next((item for item in self.records if item.version == version), None)
        if record is None:
            record = VersionRecord(version=version, title=version if title is None else title)
            self.records.append(record)
        elif title is not None:
            record.title = title
        if aliases:
            for alias in aliases:
                if alias == version:
                    continue
                if any(existing.version == alias for existing in self.records):
                    raise ValueError(f"alias conflicts with version name: {alias}")
                self.remove_alias_globally(alias)
                if alias not in record.aliases:
                    record.aliases.append(alias)
        return record

    def delete_identifier(self, identifier: str) -> tuple[str | None, list[str]]:
        for index, record in enumerate(self.records):
            if record.version == identifier:
                removed = self.records.pop(index)
                return removed.version, list(removed.aliases)
            if identifier in record.aliases:
                record.aliases = [alias for alias in record.aliases if alias != identifier]
                return None, [identifier]
        raise KeyError(f"unknown version or alias: {identifier}")

    def retitle(self, identifier: str, title: str) -> VersionRecord:
        record = self.get(identifier)
        record.title = title
        return record

    def get_properties(self, identifier: str) -> Any:
        return self.get(identifier).properties

    def get_property(self, identifier: str, path: PropertyPath) -> Any:
        return get_path(self.get(identifier).properties, path)

    def set_property(self, identifier: str, path: PropertyPath, value: Any) -> Any:
        record = self.get(identifier)
        record.properties = set_path(record.properties, path, value)
        return record.properties

    def delete_property(self, identifier: str, path: PropertyPath) -> Any:
        record = self.get(identifier)
        record.properties = delete_path(record.properties, path)
        return record.properties
