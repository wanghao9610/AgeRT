"""Model Context Protocol (MCP) client plugin package for ``agert.plugins.mcp``.

Provides ``MCPPlugin`` to connect to external MCP servers over stdio or
streamable HTTP, adapt their remote tools into ``Tool`` instances via
``MCPTool``, and manage per-session client lifecycles via ``MCPClient``.

Re-exports ``Client``, ``MCPClient``, ``MCPPlugin``, ``MCPServer``, and
``MCPTool``.
"""

from .adapter import MCPTool
from .base import Client
from .client import MCPClient
from .plugin import MCPPlugin
from .schema import MCPServer

__all__ = ["Client", "MCPClient", "MCPPlugin", "MCPServer", "MCPTool"]
