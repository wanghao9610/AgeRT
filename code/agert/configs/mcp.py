"""Model Context Protocol (MCP) client plugin and server interface configurations.

Defines ``MCPPluginConfig`` for exposing tools from external MCP servers to an
agent session, and ``MCPConfig`` for exposing an AgeRT agent as an MCP server.
"""

from __future__ import annotations

from dataclasses import dataclass

from agert.core.config import AgentConfig, Config
# Keep MCPServer at runtime because agert.utils.serialization.convert.from_dict evaluates
# dataclass field hints via typing.get_type_hints(cls).
from agert.plugins.mcp import MCPServer


@dataclass(kw_only=True)
class MCPPluginConfig(Config):
    """Plugin configuration exposing external MCP server tools as ``<server>__<tool>``.

    Attributes:
        type: Registry key identifying the MCP plugin (``"mcp"``).
        servers: List of ``MCPServer`` definitions describing stdio or HTTP
            connections to external MCP servers.
    """

    type: str = "mcp"
    # Server descriptors: stdio uses ``command``/``args``/``env``/``cwd``/``encoding``/
    # ``encoding_errors``; HTTP uses ``url``/``headers``; both accept ``name`` and ``timeout``.
    servers: list[MCPServer]


@dataclass(kw_only=True)
class MCPConfig(Config):
    """Configuration for hosting an AgeRT agent over the MCP server interface.

    Attributes:
        type: Component identifier for the MCP server interface (``"mcp"``).
        agent: Agent configuration whose plugins must include ``"cli"``; tool
            calls not auto-approved by its permissions are refused because MCP
            clients cannot respond to interactive prompts.
        sessions: Maximum number of idle sessions retained in the LRU cache
            alongside actively executing sessions before evicting the oldest.
    """

    type: str = "mcp"
    # Agent plugins must include ``cli``; calls left unapproved by its policy are refused.
    agent: AgentConfig
    # Idle sessions kept open alongside active ones; least-recently-used closes first.
    sessions: int = 8
