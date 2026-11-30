"""Top-level public API surface for the ``agert`` package.

This module exposes the primary classes, helpers, and decorators needed to
build and run agents (for example, ``from agert import Client, tool``). Rather
than importing every subsystem up front, it resolves exported attributes lazily
via ``__getattr__`` so importing one part of ``agert`` does not eagerly load
unrelated runtime, CLI, or plugin dependencies.

Exports:
    Core primitives: ``Agent``, ``AgentConfig``, ``Event``, ``Hook``,
        ``HookPoint``, ``Message``, ``RunResult``, ``Stop``.
    Application SDK: ``Client``, ``EventKind``, ``RunError``, ``load_config``,
        ``run``, ``stream``.
    Plugins and tools: ``Answer``, ``Approval``, ``Attachment``, ``Tool``,
        ``ToolResult``, ``tool``.
"""

from __future__ import annotations

import importlib
from typing import Any

# Mapping from each exported symbol name to the submodule that defines it.
# Attributes are imported on first access so importing one part of the package
# does not trigger imports of unrelated subsystems.
_MODULES: dict[str, str] = {
    "Agent": "agert.core",
    "AgentConfig": "agert.core",
    "Answer": "agert.plugins.cli",
    "Approval": "agert.plugins.cli",
    "Attachment": "agert.plugins.media",
    "Client": "agert.app.sdk",
    "Event": "agert.core.session",
    "EventKind": "agert.app.sdk",
    "Hook": "agert.core.hook",
    "HookPoint": "agert.core.hook",
    "Message": "agert.core.message",
    "RunError": "agert.app.sdk",
    "RunResult": "agert.core.session",
    "Stop": "agert.core.hook",
    "Tool": "agert.plugins.tool",
    "ToolResult": "agert.plugins.tool",
    "load_config": "agert.app.sdk",
    "run": "agert.app.sdk",
    "stream": "agert.app.sdk",
    "tool": "agert.plugins.tool",
}
__all__: list[str] = list(_MODULES)


def __getattr__(name: str) -> Any:
    """Lazily import and return a public attribute exported by ``agert``.

    Args:
        name: Attribute name requested from the top-level ``agert`` namespace.

    Returns:
        The resolved object imported from the submodule listed in ``_MODULES``.

    Raises:
        AttributeError: If ``name`` is not part of the package's public exports.
    """
    if name not in _MODULES:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(importlib.import_module(_MODULES[name]), name)


def __dir__() -> list[str]:
    """Return sorted attribute names exposed by ``agert`` for introspection.

    Returns:
        Combined sorted list of already-bound module globals and lazy exports.
    """
    return sorted({*globals(), *_MODULES})
