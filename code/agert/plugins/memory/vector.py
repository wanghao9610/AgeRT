"""In-process memory backend ranked by embedding cosine similarity."""

from __future__ import annotations

from typing import TYPE_CHECKING

from agert.core.registry import MEMORIES
from agert.utils.math.vectors import cosine_similarity
from agert.utils.process.callbacks import resolve

from .base import Memory

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Sequence

    from .schema import MemoryEntry


@MEMORIES.register("vector")
class VectorMemory(Memory):
    """Session-scoped memory store ranking entries by cosine similarity.

    Attributes:
        embed: Callable mapping a text string to a numeric embedding vector;
            may be either synchronous or asynchronous.
        entries: Chronological list of stored ``MemoryEntry`` objects.
        vectors: Parallel list of embedding vectors aligned by index with
            ``entries``.
    """

    def __init__(
        self, embed: Callable[[str], Sequence[float] | Awaitable[Sequence[float]]]
    ) -> None:
        """Initialize an empty vector memory store with an embedding function.

        Args:
            embed: Sync or async callable taking a string and returning a
                numeric embedding vector.
        """
        self.embed: Callable[[str], Sequence[float] | Awaitable[Sequence[float]]] = embed
        self.entries: list[MemoryEntry] = []
        self.vectors: list[Sequence[float]] = []

    async def add(self, entry: MemoryEntry) -> None:
        """Embed ``entry.text`` and append both vector and entry in lockstep.

        Args:
            entry: Memory record to embed and store.
        """
        # Compute the embedding before mutating either list so failures or
        # concurrent remove() calls never leave entries/vectors out of sync.
        vector = await self._embed(entry.text)
        self.vectors.append(vector)
        self.entries.append(entry)

    async def all(self) -> list[MemoryEntry]:
        """Return a shallow copy of all entries in insertion order.

        Returns:
            List of stored ``MemoryEntry`` objects, oldest first.
        """
        return list(self.entries)

    async def remove(self, entry_id: str) -> None:
        """Remove entries matching ``entry_id`` along with their aligned vectors.

        Args:
            entry_id: Identifier of the entry to remove.
        """
        kept = [i for i, entry in enumerate(self.entries) if entry.id != entry_id]
        self.entries = [self.entries[i] for i in kept]
        self.vectors = [self.vectors[i] for i in kept]

    async def search(self, query: str, k: int) -> list[MemoryEntry]:
        """Embed ``query`` and return the ``k`` entries with highest cosine score.

        Args:
            query: Natural-language query string to embed and match.
            k: Maximum number of entries to return.

        Returns:
            Top ``k`` ``MemoryEntry`` records sorted by descending cosine
            similarity.
        """
        if not self.entries or k <= 0:
            return []
        wanted = await self._embed(query)
        entries, vectors = self.entries, self.vectors
        order = sorted(
            range(len(entries)),
            key=lambda i: -cosine_similarity(wanted, vectors[i]),
        )
        return [entries[i] for i in order[:k]]

    async def _embed(self, text: str) -> Sequence[float]:
        """Invoke ``self.embed`` and await the result if it is awaitable.

        Args:
            text: Input string to embed.

        Returns:
            Embedding vector sequence for ``text``.
        """
        return await resolve(self.embed(text))
