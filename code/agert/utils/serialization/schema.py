"""Derive JSON Schema definitions from Python type annotations and signatures.

This module inspects Python callable signatures and PEP 484/585/604 type
annotations to produce JSON Schema dictionaries suitable for model tool-calling
declarations (used by ``agert.plugins.tool.func.FuncTool``).
"""

from __future__ import annotations

import functools
import inspect
from collections.abc import Callable, Iterable, Sequence
from types import NoneType, UnionType
from typing import Any, Literal, Union, get_args, get_origin

# Mapping from supported primitive/container Python types to JSON Schema type names.
_TYPES: dict[type[Any], str] = {
    str: "string",
    int: "integer",
    float: "number",
    bool: "boolean",
    list: "array",
    tuple: "array",
    dict: "object",
    NoneType: "null",
}


def annotation_schema(annotation: Any) -> dict[str, Any]:
    """Convert a Python type annotation into a JSON Schema fragment.

    Supports ``Literal[...]``, ``Union[...]`` / ``|`` unions, parameterized
    ``list[T]``, ``tuple[...]``, ``Sequence[T]``, and ``dict[K, V]``, and the
    primitive types in ``_TYPES``. Unrecognized or missing annotations (such as
    ``inspect.Parameter.empty``) yield an empty unconstrained schema ``{}``.

    Args:
        annotation: Resolved type annotation object from a parameter signature.

    Returns:
        JSON Schema dictionary describing valid values for ``annotation``.
    """
    origin, args = get_origin(annotation), get_args(annotation)
    if origin is Literal:
        return {"enum": list(args)}
    if origin in (Union, UnionType):
        options = [annotation_schema(arg) for arg in args]
        return options[0] if len(options) == 1 else {"anyOf": options}
    if origin is tuple:
        if not args:
            return {"type": "array"}
        if len(args) == 2 and args[1] is Ellipsis:
            return {"type": "array", "items": annotation_schema(args[0])}
        items = [annotation_schema(arg) for arg in args]
        if len({repr(item) for item in items}) == 1:
            return {
                "type": "array",
                "items": items[0],
                "minItems": len(args),
                "maxItems": len(args),
            }
        return {
            "type": "array",
            "prefixItems": items,
            "minItems": len(args),
            "maxItems": len(args),
        }
    if origin in (list, Sequence):
        return (
            {"type": "array", "items": annotation_schema(args[0])}
            if args
            else {"type": "array"}
        )
    if origin is dict:
        return (
            {"type": "object", "additionalProperties": annotation_schema(args[1])}
            if len(args) >= 2
            else {"type": "object"}
        )
    return {"type": _TYPES[annotation]} if annotation in _TYPES else {}


def _eval_annotation(annotation: Any, fn: Callable[..., Any]) -> Any:
    """Evaluate a postponed string annotation in ``fn``'s global and closure namespaces."""
    if not isinstance(annotation, str):
        return annotation
    target: Any = inspect.unwrap(fn)
    while isinstance(target, functools.partial):
        target = inspect.unwrap(target.func)
    namespace = getattr(target, "__globals__", None)
    if namespace is None and hasattr(target, "__call__"):
        target = inspect.unwrap(target.__call__)
        namespace = getattr(target, "__globals__", None)
    localns: dict[str, Any] = {}
    closure = getattr(target, "__closure__", None)
    code = getattr(target, "__code__", None)
    if closure and code:
        for var, cell in zip(code.co_freevars, closure):
            try:
                localns[var] = cell.cell_contents
            except ValueError:
                pass
    return eval(annotation, namespace if namespace is not None else {}, localns)


def function_schema(
    fn: Callable[..., Any], exclude: Iterable[str] = ()
) -> dict[str, Any]:
    """Build a JSON Schema ``object`` describing the parameters of ``fn``.

    Stringified annotations (for instance, in modules using
    ``from __future__ import annotations``) are evaluated lazily only for
    non-excluded parameters so ``TYPE_CHECKING``-only annotations on excluded
    parameters never fail at runtime. Parameters without default values are
    marked required.

    Args:
        fn: Target Python callable whose parameters are exported as tool inputs.
        exclude: Parameter names omitted from the schema (for example, runtime-
            injected parameters such as ``"session"``).

    Returns:
        JSON Schema object dictionary with ``"type"``, ``"properties"``, and
        ``"required"`` keys.

    Raises:
        ValueError: If a non-excluded parameter is positional-only and cannot
            be supplied by keyword arguments.
    """
    excluded = set(exclude)
    properties: dict[str, dict[str, Any]] = {}
    required: list[str] = []
    # Evaluate stringified annotations lazily after filtering excluded and variadic params.
    for name, param in inspect.signature(fn).parameters.items():
        if name in excluded:
            continue
        if param.kind in (
            inspect.Parameter.VAR_POSITIONAL,
            inspect.Parameter.VAR_KEYWORD,
        ):
            continue
        if param.kind is inspect.Parameter.POSITIONAL_ONLY:
            raise ValueError(
                f"positional-only parameter {name!r} cannot be passed by keyword"
            )
        annotation = _eval_annotation(param.annotation, fn)
        properties[name] = annotation_schema(annotation)
        if param.default is inspect.Parameter.empty:
            required.append(name)
    return {"type": "object", "properties": properties, "required": required}


def command_parameters(name: str, timeout: float) -> dict[str, Any]:
    """Build the JSON Schema for a tool running ``name`` with an optional timeout.

    Args:
        name: Required string parameter name (for example, ``"command"`` or
            ``"code"``).
        timeout: Default timeout in seconds documented in the schema field.

    Returns:
        JSON Schema object dictionary requiring ``name`` and accepting an
        optional numeric ``"timeout"``.
    """
    return {
        "type": "object",
        "properties": {
            name: {"type": "string"},
            "timeout": {
                "type": "number",
                "description": f"Seconds; default {timeout:g}.",
            },
        },
        "required": [name],
    }
