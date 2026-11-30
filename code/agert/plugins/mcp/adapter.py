"""Adapter wrapping remote MCP tools as AgeRT ``Tool`` instances."""

from __future__ import annotations

import base64
import json
from typing import TYPE_CHECKING, Any

from agert.core.message import MediaBlock, TextBlock
from agert.plugins.media.store import store_put
from agert.plugins.tool import Tool, ToolResult
from agert.utils.media.mime import detect_mime
from agert.utils.network.urls import data_url

if TYPE_CHECKING:
    from agert.core.message.base import Block
    from agert.core.session.base import Session

    from .base import Client


class MCPTool(Tool):
    """``Tool`` wrapper that delegates execution to a remote MCP server tool.

    Tools are exposed under ``"<server>__<remote_name>"`` to avoid name
    collisions across multiple connected MCP servers.

    Attributes:
        client: Connected MCP ``Client`` used to forward tool invocations.
        remote: Unprefixed tool name on the remote MCP server.
        name: Namespaced tool name registered on the AgeRT ``Session``.
        description: Human-readable tool description shown to the model.
        parameters: JSON Schema object describing accepted tool arguments.
    """

    def __init__(self, client: Client, server: str, remote: Any) -> None:
        """Initialize an AgeRT tool proxy for one remote MCP tool descriptor.

        Args:
            client: Connected MCP client used to invoke the remote tool.
            server: Logical MCP server name used as the tool-name prefix.
            remote: Remote MCP tool descriptor providing ``name``,
                ``description``, and ``input_schema``.
        """
        self.client: Client = client
        self.remote: str = remote.name
        # Prefix with the server name so identically named tools from different
        # servers never collide in Session.tools.
        self.name: str = f"{server}__{remote.name}"
        self.description: str = remote.description or remote.name
        self.parameters: dict[str, Any] = remote.input_schema

    async def execute(self, args: dict[str, Any], session: Session) -> ToolResult:
        """Execute the remote MCP tool and convert its response into blocks.

        Args:
            args: Parsed JSON argument dictionary supplied by the model.
            session: Active ``Session``, consulted for an optional ``"media"``
                store resource when converting image or audio payloads.

        Returns:
            ``ToolResult`` containing converted content blocks and the remote
            ``is_error`` status.
        """
        result = await self.client.call(self.remote, args)
        blocks: list[Block] = [_block(item, session) for item in result.content]
        # Fall back to serialized structured_content when the server omitted
        # human-readable content blocks.
        if not blocks and result.structured_content is not None:
            blocks = [TextBlock(json.dumps(result.structured_content, ensure_ascii=False))]
        return ToolResult(blocks, bool(result.is_error))


def _block(item: Any, session: Session) -> Block:
    """Convert a single MCP content item into an AgeRT ``Block``.

    Args:
        item: Content item from an MCP ``CallToolResult.content`` list.
        session: Active ``Session`` used to look up ``resources["media"]``.

    Returns:
        ``TextBlock`` for text or unsupported content types, or ``MediaBlock``
        for image/audio items (stored in ``MediaStore`` when mounted, else
        preserved as an inline ``data:`` URL).
    """
    if item.type == "text":
        return TextBlock(item.text)
    if item.type in ("image", "audio"):
        raw = base64.b64decode(item.data)
        hint = getattr(item, "mime_type", None) or getattr(item, "mimeType", "") or ""
        mime = detect_mime(raw, hint=hint)
        if mime == "application/octet-stream":
            mime = "image/png" if item.type == "image" else "audio/wav"
        media = session.resources.get("media")
        if media is not None:
            ref = store_put(media, raw, mime)
            return MediaBlock(ref.id, ref.uri, ref.mime)
        # Preserve image/audio media blocks inline when MediaPlugin is not mounted.
        return MediaBlock("", data_url(raw, mime), mime)
    if item.type == "resource":
        text = getattr(getattr(item, "resource", None), "text", None)
        if isinstance(text, str):
            return TextBlock(text)
    return TextBlock(f"[{item.type} content]")
