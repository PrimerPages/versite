from __future__ import annotations

from copy import deepcopy

import pytest

from versite.jsonpath import ListPosition, delete_path, get_path, parse_assignment, parse_path, set_path


@pytest.mark.parametrize(("expression", "expected"), [
    ("", []),
    ("release.channel", ["release", "channel"]),
    ('foo."bar"[0]["baz"]', ["foo", "bar", 0, "baz"]),
    ("'release.channel'['key=value']", ["release.channel", "key=value"]),
    ('["a b"][""]', ["a b", ""]),
    ('["a\tb"]', ["a\tb"]),
    ("links[+2]", ["links", 2]),
    ("links[-1]", ["links", -1]),
    ("links[head]", ["links", ListPosition.HEAD]),
    ("links[tail]", ["links", ListPosition.TAIL]),
    ('head["tail"]', ["head", "tail"]),
    (" release [ -1 ] . channel ", ["release", -1, "channel"]),
])
def test_parse_property_paths(expression, expected):
    assert parse_path(expression) == expected


@pytest.mark.parametrize("expression", [
    ".release", "release.", "release..channel", "release[", "release[]",
    "links[unknown]", "links[*]", 'release["unterminated]',
    'release["key"]trailing', "links[1.5]", "$.release",
])
def test_malformed_paths_are_rejected_in_full(expression):
    with pytest.raises(ValueError, match="invalid property path"):
        parse_path(expression)


@pytest.mark.parametrize(("expression", "expected_path", "expected_value"), [
    ('["key=value"]={"ok":true}', ["key=value"], '{"ok":true}'),
    ("'a=b'.channel= true ", ["a=b", "channel"], " true "),
    ('metadata={\n"supported": true\n}', ["metadata"], '{\n"supported": true\n}'),
    ("=false", [], "false"),
    ("label=a\tb", ["label"], "a\tb"),
    ('["a\tb"]=a\tb', ["a\tb"], "a\tb"),
])
def test_assignment_separator_respects_quoted_keys(expression, expected_path, expected_value):
    assert parse_assignment(expression) == (expected_path, expected_value)


@pytest.mark.parametrize(("data", "path", "value", "expected"), [
    (None, "release.channel", "stable", {"release": {"channel": "stable"}}),
    ({}, "'release.channel'", "stable", {"release.channel": "stable"}),
    ({}, '["key=value"]', False, {"key=value": False}),
    ({}, "items[2].title", "Guide", {"items": [None, None, {"title": "Guide"}]}),
    ([0, 1], "[-1]", 2, [0, 2]),
    ({"items": [2]}, "items[head]", 1, {"items": [1, 2]}),
    ({"items": [1]}, "items[tail]", 2, {"items": [1, 2]}),
    (None, "[head]", "first", ["first"]),
    (None, "", [1, 2], [1, 2]),
    ({"old": True}, "", False, False),
])
def test_set_property_values(data, path, value, expected):
    assert set_path(deepcopy(data), path, value) == expected


@pytest.mark.parametrize(("data", "path", "expected"), [
    ({"release.channel": {"key=value": False}}, '"release.channel"["key=value"]', False),
    ([{"a.b": 2}], '[0]["a.b"]', 2),
    ({"links": ["first", "last"]}, "links[-1]", "last"),
    ({}, "missing.nested", None),
    ([1], "[3]", None),
    (False, "", False),
])
def test_get_property_values(data, path, expected):
    assert get_path(data, path) == expected


@pytest.mark.parametrize(("data", "path", "expected"), [
    ({"release.channel": 1}, '["release.channel"]', {}),
    ({"links": [1, 2]}, "links[-1]", {"links": [1]}),
    ({"channel": "stable"}, "missing.nested", {"channel": "stable"}),
    ([1], "[3]", [1]),
    ({"channel": "stable"}, "", None),
])
def test_delete_property_values(data, path, expected):
    assert delete_path(deepcopy(data), path) == expected


@pytest.mark.parametrize(("function", "data", "path"), [
    (get_path, {"links": [1]}, "links[head]"),
    (delete_path, {"links": [1]}, "links[tail]"),
    (get_path, {"channel": "stable"}, "channel.name"),
    (delete_path, [], "field"),
])
def test_incompatible_operations_fail(function, data, path):
    with pytest.raises(TypeError):
        function(data, path)


@pytest.mark.parametrize(("data", "path"), [
    ({"links": []}, "links[head].title"),
    ({"links": []}, "links[tail][0]"),
    ({"channel": False}, "channel.name"),
    ([], "field"),
])
def test_set_rejects_incompatible_types_and_nonterminal_insertion(data, path):
    with pytest.raises(TypeError):
        set_path(data, path, "value")
