"""Text search package for querying local corpora during a session.

Re-exports the abstract ``Search`` contract, ``SearchHit`` result schema,
``LocalSearch`` keyword backend, and ``SearchPlugin``.
"""

from __future__ import annotations

from .base import Search
from .local import LocalSearch
from .plugin import SearchPlugin
from .schema import SearchHit

__all__ = ["LocalSearch", "Search", "SearchHit", "SearchPlugin"]
