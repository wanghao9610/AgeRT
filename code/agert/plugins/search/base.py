"""Abstract contract for text search backends used by ``SearchPlugin``."""

from __future__ import annotations

from abc import ABC, abstractmethod

from .schema import SearchHit


class Search(ABC):
    """Abstract interface for ranking and retrieving relevant text hits."""

    @abstractmethod
    async def search(self, query: str, k: int) -> list[SearchHit]:
        """Return up to ``k`` most relevant hits for ``query``, best first.

        Args:
            query: Search query string.
            k: Maximum number of ranked hits to return.

        Returns:
            List of ``SearchHit`` results ordered from highest to lowest
            relevance.
        """
