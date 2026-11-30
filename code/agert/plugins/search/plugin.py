"""Session plugin that builds a ``Search`` backend and exposes the ``search`` tool."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from agert.core.plugin import Plugin
from agert.core.registry import PLUGINS, SEARCHES
from agert.plugins.tool import tool

if TYPE_CHECKING:
    from agert.core.session.base import Session

    from .base import Search


@PLUGINS.register("search")
class SearchPlugin(Plugin):
    """Plugin registering a ``search`` tool backed by a configured ``Search``.

    Registered under ``"search"`` in ``PLUGINS``.

    Attributes:
        config: Search backend configuration dict or dataclass built via
            ``SEARCHES.build``.
        k: Maximum number of hits returned per tool invocation.
    """

    def __init__(self, search: Any, k: int = 5) -> None:
        """Configure the search backend specification and default result limit.

        Args:
            search: Configuration object or dict understood by ``SEARCHES``.
            k: Maximum number of hits returned per query.
        """
        self.config: Any = search
        self.k: int = k

    async def setup(self, session: Session) -> None:
        """Instantiate the search backend and attach the ``search`` tool.

        Args:
            session: Active ``Session`` receiving the ``search`` tool.
        """
        backend: Search = SEARCHES.build(self.config)
        k = self.k

        # Keep the docstring concise: @tool exports inspect.getdoc(fn) directly
        # as the model-facing tool description.
        @tool
        async def search(query: str) -> str:
            """Search for text and return the best matches with their sources."""
            hits = await backend.search(query, k)
            return "\n\n".join(f"[{h.source}]\n{h.text}" for h in hits) or "nothing found"

        session.add_tool(search)
