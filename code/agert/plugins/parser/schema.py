"""Immutable output schema produced by plain-text tool-call parsers."""

from __future__ import annotations

from dataclasses import dataclass

from agert.plugins.tool.schema import ToolCall


@dataclass(frozen=True)
class ParseResult:
    """Parsed assistant reply separated into prose text and extracted tool calls.

    Attributes:
        text: Assistant reply text with serialized tool-call blocks removed and
            surrounding whitespace stripped.
        calls: Ordered tuple of ``ToolCall`` objects parsed from the reply.
    """

    # Reply text after stripping matched tool-call tags.
    text: str
    calls: tuple[ToolCall, ...]
