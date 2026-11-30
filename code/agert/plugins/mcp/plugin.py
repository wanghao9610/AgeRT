"""Session plugin registering tools discovered from configured MCP servers."""

from __future__ import annotations

from contextlib import AsyncExitStack
from typing import TYPE_CHECKING, Any

from agert.core.plugin import Plugin
from agert.core.registry import PLUGINS

from .adapter import MCPTool
from .client import MCPClient
from .schema import MCPServer

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from agert.core.session.base import Session


@PLUGINS.register("mcp")
class MCPPlugin(Plugin):
    """Plugin that connects to MCP servers and registers their tools per session.

    Attributes:
        servers: Parsed ``MCPServer`` specifications for all configured servers.
        clients: Active ``MCPClient`` instances opened during the current session.
    """

    def __init__(self, servers: Iterable[MCPServer | Mapping[str, Any]]) -> None:
        """Initialize the plugin template from server definitions or dicts.

        Args:
            servers: Sequence of ``MCPServer`` instances or mapping objects
                whose keys match the fields of ``MCPServer``.
        """
        self.servers: list[MCPServer] = [
            server if isinstance(server, MCPServer) else MCPServer(**server)
            for server in servers
        ]
        self.clients: list[MCPClient] = []
        self._closers: AsyncExitStack = AsyncExitStack()

    async def setup(self, session: Session) -> None:
        """Connect each configured MCP server and register its tools on ``session``.

        Args:
            session: Active ``Session`` receiving the adapted ``MCPTool``
                instances.
        """
        # Reset per-session containers because Session shallow-copies the
        # template plugin before calling setup().
        self.clients = []
        self._closers = AsyncExitStack()
        for server in self.servers:
            client = MCPClient(server)
            self.clients.append(client)
            # Register close before connect so partial startup failures still clean up.
            self._closers.push_async_callback(client.close)
            await client.connect()
            for remote in await client.list_tools():
                session.add_tool(MCPTool(client, server.name, remote))

    async def close(self) -> None:
        """Close all MCP client connections opened during ``setup``."""
        await self._closers.aclose()
