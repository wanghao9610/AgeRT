"""Content blocks of a message and JSON dict serialization helpers.

Media payloads are referenced via ``MediaBlock`` URIs and identifiers rather than
stored inline inside messages.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, ClassVar

from .base import Block

if TYPE_CHECKING:
    from collections.abc import Mapping


@dataclass(frozen=True)
class TextBlock(Block):
    """Plain-text content block within a message or tool result.

    Attributes:
        kind: Discriminator tag ``"text"`` used in serialized dictionaries.
        text: Plain-text content payload.
        meta: Opaque provider-specific metadata preserved across turns.
    """

    kind: ClassVar[str] = "text"
    text: str
    # Opaque data the provider needs back.
    meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Normalize ``None`` metadata to an empty dictionary."""
        if self.meta is None:
            object.__setattr__(self, "meta", {})


@dataclass(frozen=True)
class ThinkBlock(Block):
    """Model reasoning/thinking content block, excluded from visible ``text``.

    Attributes:
        kind: Discriminator tag ``"think"`` used in serialized dictionaries.
        text: Reasoning trace text emitted by thinking-capable models.
        meta: Opaque provider-specific metadata such as a reasoning signature.
    """

    kind: ClassVar[str] = "think"
    text: str
    # Opaque data the provider needs back, such as a signature.
    meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Normalize ``None`` metadata to an empty dictionary."""
        if self.meta is None:
            object.__setattr__(self, "meta", {})


@dataclass(frozen=True)
class ToolCallBlock(Block):
    """Assistant-emitted tool invocation request.

    Attributes:
        kind: Discriminator tag ``"tool_call"`` used in serialized
            dictionaries.
        id: Provider-assigned call identifier paired with a ``ToolResultBlock``.
        name: Registered tool name to invoke.
        args: Parsed JSON-compatible argument mapping passed to the tool.
        meta: Opaque provider-specific metadata such as a thought signature.
    """

    kind: ClassVar[str] = "tool_call"
    id: str
    name: str
    args: dict[str, Any]
    # Opaque data the provider needs back, such as a signature.
    meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Normalize ``None`` metadata to an empty dictionary."""
        if self.meta is None:
            object.__setattr__(self, "meta", {})


@dataclass(frozen=True)
class ToolResultBlock(Block):
    """Output produced by executing a single ``ToolCallBlock``.

    Attributes:
        kind: Discriminator tag ``"tool_result"`` used in serialized
            dictionaries.
        id: Identifier of the ``ToolCallBlock`` this result answers.
        blocks: Nested content blocks (typically ``TextBlock`` or
            ``MediaBlock``) returned by the tool, coerced to a tuple.
        is_error: Whether the tool execution failed or raised an exception.
        name: Name of the tool that produced this result.
    """

    kind: ClassVar[str] = "tool_result"
    id: str
    blocks: tuple[Block, ...]
    is_error: bool = False
    name: str = ""

    def __post_init__(self) -> None:
        """Freeze ``blocks`` as a tuple so callers may pass any iterable."""
        object.__setattr__(self, "blocks", tuple(self.blocks))


@dataclass(frozen=True)
class MediaBlock(Block):
    """Reference to an external or store-backed media attachment.

    Attributes:
        kind: Discriminator tag ``"media"`` used in serialized dictionaries.
        id: Media identifier within the backing store or provider.
        uri: Locator URI or data URL pointing to the media asset.
        mime: MIME type of the referenced asset (e.g., ``"image/png"``).
        meta: Opaque provider-specific metadata preserved across turns.
    """

    kind: ClassVar[str] = "media"
    id: str
    uri: str
    mime: str
    meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Normalize ``None`` metadata to an empty dictionary."""
        if self.meta is None:
            object.__setattr__(self, "meta", {})


_KINDS: dict[str, type[Block]] = {
    cls.kind: cls
    for cls in (TextBlock, ThinkBlock, ToolCallBlock, ToolResultBlock, MediaBlock)
}


def to_dict(block: Block) -> dict[str, Any]:
    """Serialize a ``Block`` instance into a JSON-compatible dictionary.

    Args:
        block: Concrete ``Block`` instance to serialize.

    Returns:
        Dictionary containing ``"type"`` plus the block's fields, recursively
        serializing nested blocks on ``ToolResultBlock`` and omitting empty
        ``meta`` dictionaries.
    """
    data: dict[str, Any] = {"type": block.kind, **vars(block)}
    if isinstance(block, ToolResultBlock):
        data["blocks"] = [to_dict(part) for part in block.blocks]
    elif "meta" in data and not data["meta"]:
        # Keep serialized traces compact when no provider metadata is present.
        del data["meta"]
    return data


def from_dict(data: Mapping[str, Any]) -> Block:
    """Deserialize a dictionary produced by ``to_dict`` back into a ``Block``.

    Args:
        data: Mapping containing a valid ``"type"`` key and constructor fields.

    Returns:
        Reconstructed concrete ``Block`` subclass instance.

    Raises:
        ValueError: If ``"type"`` is missing or ``data["type"]`` does not match
            any known block kind.
    """
    data = dict(data)
    if "type" not in data:
        raise ValueError("missing block type")
    kind = data.pop("type")
    if kind not in _KINDS:
        raise ValueError(f"unknown block type: {kind!r}")
    if kind == "tool_result":
        data["blocks"] = [from_dict(part) for part in data["blocks"]]
    return _KINDS[kind](**data)
