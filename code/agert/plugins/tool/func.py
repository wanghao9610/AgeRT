"""Adapter and decorator for exposing plain Python callables as ``Tool`` objects.

Defines ``FuncTool``, which derives a JSON Schema from a function's type
annotations via ``agert.utils.serialization.schema.function_schema``, optionally injects the
active ``Session`` when a ``session`` parameter is declared, and supports both
synchronous and asynchronous functions via the ``@tool`` decorator.
"""

from __future__ import annotations

import inspect
from typing import TYPE_CHECKING, Any

from agert.utils.process.callbacks import resolve
from agert.utils.serialization.schema import function_schema

from .base import Tool
from .schema import ToolResult

if TYPE_CHECKING:
    from collections.abc import Callable

    from agert.core.session.base import Session


class FuncTool(Tool):
    """Wrap a synchronous or asynchronous Python callable as a ``Tool``.

    Attributes:
        fn: Underlying Python callable invoked on tool execution.
        name: Tool name advertised to the model (defaults to ``fn.__name__``).
        description: Tool description advertised to the model (defaults to
            ``inspect.getdoc(fn)``).
        parameters: JSON Schema object derived from ``fn``'s signature,
            excluding any runtime-injected ``"session"`` parameter.
    """

    def __init__(
        self,
        fn: Callable[..., Any],
        name: str | None = None,
        description: str | None = None,
    ) -> None:
        """Inspect ``fn`` to build its tool metadata and parameter schema.

        Args:
            fn: Synchronous or asynchronous callable to expose as a tool.
            name: Optional explicit tool name overriding ``fn.__name__``.
            description: Optional explicit description overriding ``fn``'s
                docstring.
        """
        self.fn: Callable[..., Any] = fn
        self.name: str = name or fn.__name__
        self.description: str = description or inspect.getdoc(fn) or ""
        # Exclude ``session`` from the model-facing JSON Schema because it is
        # injected internally at execution time.
        self.parameters: dict[str, Any] = function_schema(fn, exclude=("session",))
        self._wants_session: bool = "session" in inspect.signature(fn).parameters

    async def execute(self, args: dict[str, Any], session: Session) -> ToolResult:
        """Invoke the wrapped callable with ``args`` and normalize its output.

        Args:
            args: Parsed JSON argument dictionary from the model's tool call.
            session: Active ``Session`` injected as ``session=...`` if ``fn``
                declares a ``session`` parameter.

        Returns:
            ``ToolResult`` returned directly by ``fn``, or ``ToolResult.of``
            wrapping ``str(value)`` for plain return values.
        """
        # Copy args so injecting ``session`` never mutates the caller's dict.
        kwargs = dict(args)
        if self._wants_session:
            kwargs["session"] = session
        value = await resolve(self.fn(**kwargs))
        return value if isinstance(value, ToolResult) else ToolResult.of(str(value))


def tool(
    fn: Callable[..., Any] | None = None,
    *,
    name: str | None = None,
    description: str | None = None,
) -> FuncTool | Callable[[Callable[..., Any]], FuncTool]:
    """Decorate a callable as a ``FuncTool`` with or without arguments.

    Supports both ``@tool`` and ``@tool(name=..., description=...)`` forms.

    Args:
        fn: Target callable when used as a bare ``@tool`` decorator, or
            ``None`` when called with keyword overrides.
        name: Optional tool name override passed to ``FuncTool``.
        description: Optional tool description override passed to ``FuncTool``.

    Returns:
        A ``FuncTool`` instance when ``fn`` is given, otherwise a decorator
        returning ``FuncTool``.
    """
    if fn is not None:
        return FuncTool(fn, name, description)
    return lambda fn: FuncTool(fn, name, description)
