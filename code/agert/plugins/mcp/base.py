"""Abstract client contract for communicating with an MCP server."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class Client(ABC):
    """Abstract connection contract to a single MCP server.

    Implementations manage transport setup and teardown while exposing tool
    discovery and invocation to ``MCPPlugin`` and ``MCPTool``.
    """

    @abstractmethod
    async def connect(self) -> None:
        """Establish the underlying connection and complete server initialization."""

    @abstractmethod
    async def list_tools(self) -> list[Any]:
        """Retrieve all tool descriptors advertised by the connected server.

        Returns:
            List of remote tool descriptor objects exposing ``name``,
            ``description``, and ``input_schema`` attributes.
        """

    @abstractmethod
    async def call(self, name: str, args: dict[str, Any]) -> Any:
        """Invoke a remote tool on the server.

        Args:
            name: Unprefixed tool name registered on the remote MCP server.
            args: JSON-compatible argument mapping passed to the tool.

        Returns:
            Server tool-call result exposing ``content``,
            ``structured_content``, and ``is_error`` attributes.
        """

    @abstractmethod
    async def close(self) -> None:
        """Close the server connection and release any background transport tasks."""
