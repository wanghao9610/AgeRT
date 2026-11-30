"""Convert between dataclasses and plain JSON-compatible containers.

This module implements recursive serialization (``to_dict``) and typed
deserialization (``from_dict``) for dataclasses, nested dataclasses, unions,
lists, tuples, and dictionaries. It is used primarily by
``agert.core.config.Config`` to load and dump agent configurations without
third-party serialization dependencies.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import MISSING, fields, is_dataclass
from types import NoneType, UnionType
from typing import Any, TypeVar, Union, get_args, get_origin, get_type_hints

_T = TypeVar("_T")


def to_dict(value: Any) -> Any:
    """Recursively convert a dataclass instance and nested containers to plain dicts/lists.

    Args:
        value: Dataclass instance, mapping, sequence, or scalar value to convert.

    Returns:
        Equivalent structure with dataclass instances turned into ``dict``
        objects and tuples turned into ``list`` objects.
    """
    # Check ``not isinstance(value, type)`` because ``is_dataclass`` is also True for classes.
    if is_dataclass(value) and not isinstance(value, type):
        return {f.name: to_dict(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, Mapping):
        return {key: to_dict(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_dict(item) for item in value]
    return value


def from_dict(cls: type[_T], data: Mapping[str, Any], path: str | None = None) -> _T:
    """Construct dataclass ``cls`` recursively from a mapping of field values.

    Args:
        cls: Target dataclass type to instantiate.
        data: Mapping whose keys correspond to ``init=True`` fields on ``cls``.
        path: Dotted field path prefix used in error messages for nested fields;
            defaults to ``cls.__name__``.

    Returns:
        New instance of ``cls`` with nested dataclasses and typed containers
        recursively converted according to ``cls``'s type hints.

    Raises:
        TypeError: If ``data`` is not a mapping.
        ValueError: If ``data`` contains a key that is not an ``init`` field of
            ``cls``, identifying the offending field path.
    """
    path = path or cls.__name__
    if not isinstance(data, Mapping):
        raise TypeError(f"expected mapping for {path}, got {type(data).__name__}")
    hints = get_type_hints(cls)
    names = {f.name for f in fields(cls) if f.init}
    for key in data:
        if key not in names:
            raise ValueError(f"unknown field: {path}.{key}")
    return cls(
        **{key: _convert(hints.get(key, Any), item, f"{path}.{key}") for key, item in data.items()}
    )


def _pick_union(options: list[Any], value: Any) -> Any:
    """Select the most compatible non-``None`` branch of a union for ``value``."""
    if isinstance(value, Mapping):
        dataclasses_in_union = [
            arg for arg in options if is_dataclass(arg) and isinstance(arg, type)
        ]
        for arg in dataclasses_in_union:
            init_fields = [f for f in fields(arg) if f.init]
            allowed = {f.name for f in init_fields}
            required = {
                f.name
                for f in init_fields
                if f.default is MISSING and f.default_factory is MISSING
            }
            if required.issubset(value) and set(value).issubset(allowed):
                return arg
        for arg in options:
            if arg is dict or get_origin(arg) in (dict, Mapping):
                return arg
        return dataclasses_in_union[0] if dataclasses_in_union else None
    if isinstance(value, (list, tuple)):
        for arg in options:
            if arg in (list, tuple) or get_origin(arg) in (list, tuple):
                return arg
        return None
    for arg in options:
        if isinstance(arg, type) and type(value) is arg:
            return arg
    for arg in options:
        if isinstance(arg, type) and not is_dataclass(arg) and isinstance(value, arg):
            return arg
    return None


def _convert(hint: Any, value: Any, path: str) -> Any:
    """Convert a single parsed value according to a resolved field type hint.

    Args:
        hint: Target type annotation for the field or container element.
        value: Raw value parsed from configuration or dictionary input.
        path: Dotted/indexed field path forwarded into nested ``from_dict`` calls.

    Returns:
        Converted value matching ``hint`` when ``hint`` is a dataclass, union,
        or parameterized ``list``/``tuple``/``dict``; otherwise ``value`` as-is.
    """
    origin, args = get_origin(hint), get_args(hint)
    if origin in (Union, UnionType):
        if value is None:
            return None
        options = [arg for arg in args if arg is not NoneType]
        chosen = _pick_union(options, value)
        return _convert(chosen, value, path) if chosen is not None else value
    if is_dataclass(hint) and isinstance(hint, type) and isinstance(value, Mapping):
        return from_dict(hint, value, path)
    if (hint is tuple or (origin is tuple and not args)) and isinstance(value, (list, tuple)):
        return tuple(value)
    if origin in (list, tuple) and args and isinstance(value, (list, tuple)):
        if origin is tuple and not (len(args) == 2 and args[1] is Ellipsis):
            return tuple(
                _convert(args[index], item, f"{path}[{index}]")
                if index < len(args)
                else item
                for index, item in enumerate(value)
            )
        item_type = args[0]
        return origin(
            _convert(item_type, item, f"{path}[{index}]")
            for index, item in enumerate(value)
        )
    if origin in (dict, Mapping) and len(args) >= 2 and isinstance(value, Mapping):
        return {
            key: _convert(args[1], item, f"{path}.{key}") for key, item in value.items()
        }
    return value
