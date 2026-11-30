"""Immutable ``Message`` container pairing a conversation role with blocks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from .base import Block
from .block import (
    TextBlock,
    ToolCallBlock,
    ToolResultBlock,
    from_dict,
    to_dict,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

_ROLES: set[str] = {"system", "user", "assistant", "tool"}


@dataclass(frozen=True)
class Message:
    """Immutable conversation message composed of typed content blocks.

    Attributes:
        role: Conversation role; must be one of ``"system"``, ``"user"``,
            ``"assistant"``, or ``"tool"``.
        blocks: Ordered tuple of ``Block`` instances forming the message body.
    """

    role: str
    blocks: tuple[Block, ...]

    def __post_init__(self) -> None:
        """Validate ``role`` and freeze ``blocks`` as a tuple.

        Raises:
            ValueError: If ``role`` is not one of the allowed conversation
                roles.
        """
        if self.role not in _ROLES:
            raise ValueError(f"unknown role: {self.role!r}")
        object.__setattr__(self, "blocks", tuple(self.blocks))

    @classmethod
    def of(cls, role: str, text: str) -> Message:
        """Construct a single-text-block ``Message`` for ``role``.

        Args:
            role: Conversation role for the new message.
            text: Plain-text payload wrapped in a ``TextBlock``.

        Returns:
            New ``Message`` containing one ``TextBlock``.
        """
        return cls(role, (TextBlock(text),))

    @property
    def text(self) -> str:
        """Concatenate all visible text blocks, excluding thinking and calls.

        Returns:
            Combined visible text across top-level ``TextBlock`` entries and
            nested ``ToolResultBlock`` payloads.
        """
        return "".join(_visible(block) for block in self.blocks)

    @property
    def calls(self) -> list[ToolCallBlock]:
        """Return all ``ToolCallBlock`` entries requested in this message.

        Returns:
            List of tool call blocks in the order they appear in ``blocks``.
        """
        return [block for block in self.blocks if isinstance(block, ToolCallBlock)]

    def to_dict(self) -> dict[str, Any]:
        """Serialize this message and its blocks into a JSON-compatible dict.

        Returns:
            Dictionary with ``"role"`` and serialized ``"blocks"`` list.
        """
        return {"role": self.role, "blocks": [to_dict(block) for block in self.blocks]}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Message:
        """Reconstruct a ``Message`` from a dictionary produced by ``to_dict``.

        Args:
            data: Mapping containing ``"role"`` and serialized ``"blocks"``.

        Returns:
            Reconstructed ``Message`` instance.
        """
        return cls(data["role"], [from_dict(block) for block in data["blocks"]])


def _visible(block: Block) -> str:
    """Extract user-visible text recursively from a single ``Block``.

    Args:
        block: Content block to inspect.

    Returns:
        Text contained in ``TextBlock`` or nested inside ``ToolResultBlock``;
        empty string for thinking, tool-call, or media blocks.
    """
    if isinstance(block, TextBlock):
        return block.text
    if isinstance(block, ToolResultBlock):
        return "".join(_visible(part) for part in block.blocks)
    return ""
