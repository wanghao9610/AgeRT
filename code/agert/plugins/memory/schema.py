"""Immutable record schema for entries persisted in a ``Memory`` store."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class MemoryEntry:
    """Single note or memory item stored for retrieval across turns.

    Attributes:
        id: Unique identifier for this memory entry.
        text: Natural-language content indexed and surfaced during recall.
        meta: Optional caller-supplied metadata associated with the entry.
    """

    id: str
    text: str
    meta: dict[str, Any] = field(default_factory=dict)
