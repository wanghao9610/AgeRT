"""Abstract contract for agent memory storage and retrieval backends."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .schema import MemoryEntry


class Memory(ABC):
    """Abstract interface for storing, listing, searching, and removing memories."""

    @abstractmethod
    async def add(self, entry: MemoryEntry) -> None:
        """Persist a new ``MemoryEntry`` in the store.

        Args:
            entry: Memory record to index and store.
        """

    @abstractmethod
    async def search(self, query: str, k: int) -> list[MemoryEntry]:
        """Return up to ``k`` most relevant entries ordered best-first.

        Args:
            query: Natural-language search query.
            k: Maximum number of matching entries to return.

        Returns:
            List of matching ``MemoryEntry`` instances sorted by descending
            relevance.
        """

    @abstractmethod
    async def all(self) -> list[MemoryEntry]:
        """Return every stored memory entry in insertion (oldest-first) order.

        Returns:
            List containing all entries currently held by the store.
        """

    @abstractmethod
    async def remove(self, entry_id: str) -> None:
        """Delete the entry matching ``entry_id`` if present.

        Args:
            entry_id: Identifier of the ``MemoryEntry`` to remove.
        """
