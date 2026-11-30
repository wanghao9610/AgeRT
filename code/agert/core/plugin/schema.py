"""Structural contracts for capabilities a plugin may register on a session.

This module defines the lightweight protocols (``ToolOutput``, ``SessionTool``)
and callback alias (``Contributor``) consumed by ``Session`` and ``Context``
without requiring plugins to inherit from concrete tool or block classes inside
``agert.plugins``.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from agert.core.message.base import Block
    from agert.core.session.base import Session


class ToolOutput(Protocol):
    """Structural protocol for the return value of ``SessionTool.execute``.

    Attributes:
        blocks: Ordered tuple of content ``Block`` items produced by the tool.
        is_error: Whether the tool execution represents an error condition.
    """

    blocks: tuple[Block, ...]
    is_error: bool


class SessionTool(Protocol):
    """Structural protocol for a callable tool registered on a ``Session``.

    Attributes:
        name: Unique tool identifier advertised to the model and matched against
            incoming ``ToolCallBlock`` requests.
    """

    name: str

    def schema(self) -> dict[str, Any]:
        """Return the tool definition in OpenAI function-calling schema format.

        Returns:
            Dictionary describing the tool's name, description, and JSON Schema
            parameters.
        """

    async def execute(self, args: dict[str, Any], session: Session) -> ToolOutput:
        """Execute the tool with parsed arguments inside the given session.

        Args:
            args: Parsed JSON argument mapping supplied by the model's tool call.
            session: Active ``Session`` providing access to shared resources and
                execution context.

        Returns:
            ``ToolOutput`` containing result content blocks and an error flag.
        """
        ...


# Async callable taking a ``Session`` and returning extra text appended to the
# compiled system prompt; kept as a string forward ref for runtime safety.
Contributor = Callable[["Session"], Awaitable[str]]
