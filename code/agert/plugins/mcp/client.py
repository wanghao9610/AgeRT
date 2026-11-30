"""Task-isolated MCP client managing a single server connection."""

from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
from typing import TYPE_CHECKING, Any

from .base import Client

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    import mcp
    import mcp.types as mcp_types

    from .schema import MCPServer


class MCPClient(Client):
    """Connect to an ``MCPServer`` using the ``mcp`` SDK inside a dedicated task.

    The connection lives in its own ``asyncio.Task`` because the MCP library's
    anyio cancel scopes must be entered and exited within the same task, and a
    connection failure must not cancel the caller's session task.

    Attributes:
        server: Immutable ``MCPServer`` configuration describing transport and
            timeouts.
    """

    def __init__(self, server: MCPServer) -> None:
        """Initialize an unconnected client wrapper for ``server``.

        Args:
            server: Target server connection specification.
        """
        self.server: MCPServer = server
        self._client: mcp.Client | None = None
        self._task: asyncio.Task[None] | None = None
        self._stop: asyncio.Event = asyncio.Event()

    async def connect(self) -> None:
        """Spawn the background connection task and wait until the client is ready.

        If initialization fails or is cancelled while waiting, ``close`` is
        awaited before re-raising so no background task leaks.

        Raises:
            BaseException: Any transport, initialization, or cancellation error
                raised before the MCP handshake completes.
        """
        ready: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        self._stop.clear()
        self._task = asyncio.create_task(self._serve(ready))
        try:
            await ready
        except BaseException:
            # Tear down the background task cleanly if connect() failed or was cancelled.
            await self.close()
            raise

    async def list_tools(self) -> list[mcp_types.Tool]:
        """Fetch all tools exposed by the server, following pagination cursors.

        Returns:
            Complete list of ``mcp.types.Tool`` objects across all pages.
        """
        assert self._client is not None
        tools: list[mcp_types.Tool] = []
        cursor: str | None = None
        while True:
            result = await self._client.list_tools(cursor=cursor)
            tools += result.tools
            cursor = result.next_cursor
            if not cursor:
                return tools

    async def call(self, name: str, args: dict[str, Any]) -> mcp_types.CallToolResult:
        """Invoke a remote tool by name with JSON arguments.

        Args:
            name: Unprefixed tool name on the remote MCP server.
            args: Argument mapping forwarded to ``call_tool``.

        Returns:
            ``CallToolResult`` returned by the MCP server.
        """
        assert self._client is not None
        return await self._client.call_tool(name, args)

    async def close(self) -> None:
        """Signal the background connection task to stop and await its teardown."""
        if self._task is None:
            return
        task, self._task = self._task, None
        # Cancel immediately if the task has not even finished connecting yet;
        # otherwise signal _stop so _connect exits its async context cleanly.
        if self._client is None:
            task.cancel()
        self._stop.set()
        interrupted = False
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                if not task.done():
                    interrupted = True
                    task.cancel()
            except Exception:
                break
        if not task.cancelled():
            exc = task.exception()
            if exc is not None and not interrupted:
                raise exc
        if interrupted:
            raise asyncio.CancelledError

    async def _serve(self, ready: asyncio.Future[None]) -> None:
        """Own the MCP context lifecycle inside a single task until stopped.

        Args:
            ready: Future resolved once the MCP client is connected, or failed
                with the startup exception.
        """
        try:
            async with self._connect() as client:
                self._client = client
                if not ready.done():
                    ready.set_result(None)
                if ready.cancelled():
                    return
                await self._stop.wait()
        except asyncio.CancelledError:
            if not ready.done():
                ready.cancel()
            elif not ready.cancelled():
                raise
        except BaseException as error:
            # Startup errors are surfaced to connect(); post-ready errors
            # belong to the background task itself.
            if not ready.done():
                ready.set_exception(error)
            elif not ready.cancelled():
                raise
        finally:
            self._client = None

    @asynccontextmanager
    async def _connect(self) -> AsyncIterator[mcp.Client]:
        """Open the configured stdio or streamable HTTP MCP client context.

        Yields:
            Connected ``mcp.Client`` session ready for ``list_tools`` and
            ``call_tool`` calls.
        """
        # Import mcp lazily so callers without the optional mcp package only
        # fail when an MCP server is actually configured and connected.
        import mcp
        from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

        server = self.server
        async with AsyncExitStack() as stack:
            if server.url and server.headers:
                http = await stack.enter_async_context(
                    create_mcp_http_client(headers=server.headers)
                )
                target: Any = streamable_http_client(server.url, http_client=http)
            elif server.url:
                target = server.url
            else:
                target = mcp.StdioServerParameters(
                    command=server.command,
                    args=list(server.args),
                    env=server.env,
                    cwd=server.cwd,
                    encoding=server.encoding,
                    encoding_error_handler=server.encoding_errors,
                )
            yield await stack.enter_async_context(
                mcp.Client(target, read_timeout_seconds=server.timeout)
            )
