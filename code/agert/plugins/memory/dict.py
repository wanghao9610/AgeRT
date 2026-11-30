"""In-process memory backend using lightweight keyword-overlap scoring."""

from __future__ import annotations

from typing import TYPE_CHECKING

from agert.core.registry import MEMORIES
from agert.utils.text.keywords import terms

from .base import Memory

if TYPE_CHECKING:
    from .schema import MemoryEntry


@MEMORIES.register("dict")
class DictMemory(Memory):
    """Session-scoped in-memory store ranked by multiset term overlap.

    Attributes:
        entries: Chronological list of stored ``MemoryEntry`` records.
    """

    def __init__(self) -> None:
        """Initialize an empty in-process memory list."""
        self.entries: list[MemoryEntry] = []

    async def add(self, entry: MemoryEntry) -> None:
        """Append ``entry`` to the in-memory store.

        Args:
            entry: Memory record to store.
        """
        self.entries.append(entry)

    async def all(self) -> list[MemoryEntry]:
        """Return a shallow copy of all entries in insertion order.

        Returns:
            List of all stored ``MemoryEntry`` objects, oldest first.
        """
        return list(self.entries)

    async def remove(self, entry_id: str) -> None:
        """Remove all entries matching ``entry_id``.

        Args:
            entry_id: Identifier of the entry to delete.
        """
        self.entries = [entry for entry in self.entries if entry.id != entry_id]

    async def search(self, query: str, k: int) -> list[MemoryEntry]:
        """Rank stored entries by keyword intersection count against ``query``.

        Args:
            query: Search string tokenized via ``agert.utils.text.keywords.terms``.
            k: Maximum number of positive-scoring entries to return.

        Returns:
            Up to ``k`` entries with non-zero term overlap, sorted by
            descending overlap score (ties preserve insertion order).
        """
        if k <= 0:
            return []
        wanted = terms(query)
        # Multiset intersection sums min(count_query, count_entry) per token.
        scored = [(sum((wanted & terms(e.text)).values()), e) for e in self.entries]
        scored.sort(key=lambda item: -item[0])
        return [entry for score, entry in scored[:k] if score > 0]
