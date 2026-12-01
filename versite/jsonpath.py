from __future__ import annotations

from enum import Enum
import re
from typing import Any

import pyparsing as pp


class ListPosition(Enum):
    HEAD = "head"
    TAIL = "tail"


PathStep = str | int | ListPosition
PropertyPath = str | list[PathStep]

_string = pp.QuotedString('"') | pp.QuotedString("'")
_field = pp.Word(pp.alphas + "_-", pp.alphanums + "_-") | _string
_index = (
    pp.Suppress("[")
    + (
        pp.common.signed_integer
        | pp.Keyword("head").set_parse_action(lambda: ListPosition.HEAD)
        | pp.Keyword("tail").set_parse_action(lambda: ListPosition.TAIL)
        | _string
    )
    + pp.Suppress("]")
)
_steps = pp.Group((_field | _index) + pp.ZeroOrMore((pp.Suppress(".") + _field) | _index))
# Keep literal tabs in quoted keys and assignment values unchanged.
_path = pp.Optional(_steps, default=[]).parse_with_tabs()
_assignment = (
    _path + pp.Suppress("=") + pp.Regex(r".*", flags=re.DOTALL).leave_whitespace()
).parse_with_tabs()


def parse_path(expression: str) -> list[PathStep]:
    try:
        return list(_path.parse_string(expression, parse_all=True)[0])
    except pp.ParseBaseException as exc:
        raise ValueError(f"invalid property path: {expression!r}") from exc


def parse_assignment(expression: str) -> tuple[list[PathStep], str]:
    try:
        steps, value = _assignment.parse_string(expression, parse_all=True)
        return list(steps), value
    except pp.ParseBaseException as exc:
        raise ValueError(f"invalid property assignment: {expression!r}; expected PATH=VALUE") from exc


def _check_container(data: Any, step: PathStep) -> None:
    if isinstance(step, str) and isinstance(data, dict):
        return
    if isinstance(step, int) and isinstance(data, list):
        return
    raise TypeError(f"incompatible value or operation for property path step {step!r}")


def get_path(data: Any, path: PropertyPath) -> Any:
    steps = parse_path(path) if isinstance(path, str) else path
    for step in steps:
        _check_container(data, step)
        try:
            data = data[step]
        except (KeyError, IndexError):
            return None
    return data


def set_path(data: Any, path: PropertyPath, value: Any) -> Any:
    steps = parse_path(path) if isinstance(path, str) else path
    if not steps:
        return value
    step, remaining = steps[0], steps[1:]
    if isinstance(step, str):
        if data is None:
            data = {}
        _check_container(data, step)
        data[step] = set_path(data.get(step), remaining, value)
    else:
        if data is None:
            data = []
        if not isinstance(data, list):
            raise TypeError(f"expected an array for property path step {step!r}")
        if isinstance(step, ListPosition):
            if remaining:
                raise TypeError("head and tail are only allowed as the last step when setting a property")
            if step is ListPosition.HEAD:
                data.insert(0, value)
            else:
                data.append(value)
        else:
            if step >= len(data):
                data.extend([None] * (step - len(data) + 1))
            data[step] = set_path(data[step], remaining, value)
    return data


def delete_path(data: Any, path: PropertyPath) -> Any:
    steps = parse_path(path) if isinstance(path, str) else path
    if not steps:
        return None
    current = data
    for step in steps[:-1]:
        _check_container(current, step)
        try:
            current = current[step]
        except (KeyError, IndexError):
            return data
    _check_container(current, steps[-1])
    try:
        del current[steps[-1]]
    except (KeyError, IndexError):
        pass
    return data
