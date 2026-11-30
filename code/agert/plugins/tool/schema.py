"""Immutable tool-call request and tool-result output schemas.

Defines ``ToolCall`` (parsed tool invocation produced by text-based tool-call
parsers) and ``ToolResult`` (content blocks and error status returned by
``Tool.execute``, conforming to ``agert.core.plugin.schema.ToolOutput``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from agert.core.message import TextBlock
from agert.core.message.base import Block


@dataclass(frozen=True)
class ToolCall:
    """Parsed tool invocation emitted by a model or tool-call parser.

    Attributes:
        id: Call identifier correlating this request with its result message.
        name: Registered tool name to invoke.
        args: Parsed JSON-compatible argument mapping for the tool.
    """

    id: str
    name: str
    args: dict[str, Any]


@dataclass(frozen=True)
class ToolResult:
    """Immutable output returned by ``Tool.execute``.

    Attributes:
        blocks: Ordered tuple of content ``Block`` items produced by the tool.
        is_error: Whether the tool invocation failed or reported an error.
    """

    blocks: tuple[Block, ...]
    is_error: bool = False

    def __post_init__(self) -> None:
        """Freeze ``blocks`` as a tuple so callers may pass any iterable."""
        object.__setattr__(self, "blocks", tuple(self.blocks))

    @classmethod
    def of(cls, text: str, is_error: bool = False) -> ToolResult:
        """Construct a single-``TextBlock`` ``ToolResult``.

        Args:
            text: Plain-text tool output payload.
            is_error: Whether this result represents a tool execution error.

        Returns:
            New ``ToolResult`` wrapping ``text`` in a ``TextBlock``.
        """
        return cls((TextBlock(text),), is_error)
