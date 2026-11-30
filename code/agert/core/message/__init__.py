"""Message and content-block primitives for ``agert.core.message``.

Re-exports the ``Block`` base contract, concrete block dataclasses
(``TextBlock``, ``ThinkBlock``, ``ToolCallBlock``, ``ToolResultBlock``,
``MediaBlock``), and the immutable ``Message`` container.
"""

from .base import Block
from .block import MediaBlock, TextBlock, ThinkBlock, ToolCallBlock, ToolResultBlock
from .schema import Message

__all__ = [
    "Block",
    "MediaBlock",
    "Message",
    "TextBlock",
    "ThinkBlock",
    "ToolCallBlock",
    "ToolResultBlock",
]
