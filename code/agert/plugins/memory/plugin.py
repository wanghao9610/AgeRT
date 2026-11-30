"""Session plugin providing ``remember``/``recall`` tools and automatic recall."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from uuid import uuid4

from agert.core.plugin import Plugin
from agert.core.registry import MEMORIES, PLUGINS
from agert.plugins.tool import tool

from .schema import MemoryEntry

if TYPE_CHECKING:
    from agert.core.session.base import Session

    from .base import Memory


@PLUGINS.register("memory")
class MemoryPlugin(Plugin):
    """Plugin attaching a configured ``Memory`` backend, tools, and recall contributor.

    During ``setup``, the constructed store is exposed at
    ``session.resources["memory"]``, ``remember`` and ``recall`` tools are
    registered, and a system-prompt contributor injects the top-``k`` entries
    matching the latest user message.

    Attributes:
        config: Store configuration passed to ``MEMORIES.build``.
        k: Maximum number of entries returned by ``recall`` and injected into
            the system prompt on each turn.
    """

    def __init__(self, store: Any, k: int = 5) -> None:
        """Configure the memory plugin with a store config and recall limit.

        Args:
            store: Configuration dictionary or dataclass resolved via
                ``MEMORIES.build``.
            k: Number of top-matching memories returned per search.
        """
        self.config: Any = store
        self.k: int = k

    async def setup(self, session: Session) -> None:
        """Instantiate the memory store and register tools and contributor.

        Args:
            session: Active ``Session`` receiving ``resources["memory"]``,
                ``remember``, ``recall``, and the recall contributor.
        """
        store: Memory = MEMORIES.build(self.config)
        session.resources["memory"] = store
        k = self.k

        @tool
        async def remember(text: str) -> str:
            """Save a note to memory."""
            await store.add(MemoryEntry(uuid4().hex, text))
            return "saved"

        @tool
        async def recall(query: str) -> str:
            """Search memory."""
            entries = await store.search(query, k)
            return "\n".join(entry.text for entry in entries) or "nothing found"

        async def contribute(session: Session) -> str:
            """Inject memories relevant to the most recent user message."""
            # Query against the latest user turn rather than assistant/tool text.
            query = next(
                (m.text for m in reversed(session.messages) if m.role == "user"), ""
            )
            entries = await store.search(query, k) if query else []
            if not entries:
                return ""
            return "Relevant memories:\n" + "\n".join(f"- {e.text}" for e in entries)

        session.add_tool(remember)
        session.add_tool(recall)
        session.add_contributor(contribute)
