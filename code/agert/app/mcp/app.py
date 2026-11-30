"""MCP server lifecycle, session pool, and exposed ``agert`` / ``agert_reply`` tools.

Hosts an ``Agent`` over Model Context Protocol stdio transport, maintaining an
LRU-bounded pool of stateful ``Client`` sessions and rejecting tool calls whose
permissions require interactive approval.
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import inspect
import os
import signal
import sys
from typing import TYPE_CHECKING, Any

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from agert.app.sdk import Client, EventKind, RunError
from agert.core import Agent
from agert.plugins.cli import CLIPlugin
from agert.plugins.media.ingest import build_user_message

from .schema import Chat, Reply

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Sequence

    from agert.configs import MCPConfig
    from agert.plugins.cli import Approval


class MCP:
    """MCP server hosting pooled agent conversations in a single process.

    Because MCP tool callers cannot answer interactive permission prompts, any
    tool call not auto-approved by the agent's ``cli`` plugin policy is refused.

    Attributes:
        config: Validated ``MCPConfig`` holding the agent configuration and
            maximum idle session capacity.
        agent: Shared stateless ``Agent`` instance used to open new sessions.
        chats: Mapping from session ID to active ``Chat`` wrapper, ordered
            from least-recently used to most-recently used.
        stopping: Whether server shutdown has begun and new sessions are refused.
        server: Underlying ``MCPServer`` exposing ``agert`` and
            ``agert_reply`` tools over stdio.
    """

    def __init__(self, cfg: MCPConfig) -> None:
        """Build the shared agent and register MCP tools on the stdio server.

        Args:
            cfg: Top-level MCP server configuration whose agent plugins must
                include ``cli``.

        Raises:
            ValueError: If the built agent does not include a ``CLIPlugin``.
        """
        self.config: MCPConfig = cfg
        self.agent: Agent = Agent.build(cfg.agent)
        if not any(isinstance(plugin, CLIPlugin) for plugin in self.agent.plugins):
            raise ValueError("the agent's plugins must include cli")
        # Ordered by recency (LRU at front, most recently used at back).
        self.chats: dict[str, Chat] = {}
        self.stopping: bool = False
        self.server: MCPServer = MCPServer("agert", lifespan=self._lifespan, log_level="WARNING")
        for name, tool in (("agert", self._ask), ("agert_reply", self._reply)):
            self.server.add_tool(tool, name=name, description=inspect.getdoc(tool))

    async def run(self) -> None:
        """Serve MCP requests on stdio until EOF or ``SIGINT`` / ``SIGTERM``."""
        stop, loop = asyncio.Event(), asyncio.get_running_loop()

        def leave(number: int) -> None:
            """Request graceful shutdown on first signal; restore default on second."""
            stop.set()
            # A second signal terminates immediately if teardown blocks.
            loop.remove_signal_handler(number)
            signal.signal(number, signal.SIG_DFL)

        for number in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(number, leave, number)
        # Serves until stdin reaches EOF or a termination signal fires.
        serving = asyncio.create_task(self.server.run_stdio_async())
        leaving = asyncio.create_task(stop.wait())
        try:
            await asyncio.wait({serving, leaving}, return_when=asyncio.FIRST_COMPLETED)
            if serving.done():
                leaving.cancel()
                await asyncio.gather(leaving, return_exceptions=True)
                return await serving
        finally:
            for number in (signal.SIGINT, signal.SIGTERM):
                loop.remove_signal_handler(number)
        await self._end()
        # Force exit because MCP's blocking stdio reader thread stays alive otherwise.
        os._exit(0)

    @asynccontextmanager
    async def _lifespan(self, server: MCPServer) -> AsyncIterator[None]:
        """Manage server lifespan by closing all pooled sessions on shutdown.

        Args:
            server: ``MCPServer`` instance entering its lifespan context.

        Yields:
            Control to the running MCP server loop before tearing down chats.
        """
        try:
            yield
        finally:
            await self._end()

    async def _end(self) -> None:
        """Close every open chat session concurrently and log any teardown errors."""
        self.stopping = True
        chats = list(self.chats.values())
        self.chats.clear()
        ends = [self._close(chat) for chat in chats]
        for error in await asyncio.gather(*ends, return_exceptions=True):
            if error is not None:
                print(f"{type(error).__name__}: {error}", file=sys.stderr)

    async def _ask(
        self,
        prompt: str,
        ctx: Context,
        attachments: list[str] | None = None,
    ) -> Reply:
        """Give a task to AgeRT, an agent with its own tools, in a new session.

        It knows only what the prompt says, and works in the directory of this server.

        Args:
            prompt: Initial task instruction or user prompt to send to the agent.
            ctx: MCP request context used to report tool-call progress.
            attachments: Optional list of workspace file paths (images, videos,
                PDF, or Office documents) to attach to the prompt.

        Returns:
            ``Reply`` containing the new ``session_id``, final reply text, and
            any early-stop reason.
        """
        return await self._send(await self._open(), prompt, ctx, attachments or ())

    async def _reply(
        self,
        session_id: str,
        prompt: str,
        ctx: Context,
        attachments: list[str] | None = None,
    ) -> Reply:
        """Go on with a session of AgeRT, which remembers what was said and done in it.

        Args:
            session_id: Identifier returned by a prior ``agert`` or
                ``agert_reply`` call.
            prompt: Follow-up prompt or instruction for the existing session.
            ctx: MCP request context used to report tool-call progress.
            attachments: Optional list of workspace file paths to attach.

        Returns:
            ``Reply`` containing the ``session_id``, final reply text, and any
            early-stop reason.

        Raises:
            ToolError: If ``session_id`` does not correspond to an open session
                in this process.
        """
        # Pop and re-insert to move this session to the MRU tail of self.chats.
        chat = self.chats.pop(session_id, None)
        if chat is None:
            raise ToolError(f"there is no session {session_id!r} (any more); start one with agert")
        self.chats[session_id] = chat
        return await self._send(chat, prompt, ctx, attachments or ())

    async def _open(self) -> Chat:
        """Open a fresh ``Chat`` session, evicting the oldest idle session if full.

        Returns:
            Newly entered and registered ``Chat`` instance.
        """
        if self.stopping:
            raise ToolError("server is shutting down")
        # Evict only unlocked (idle) sessions so in-flight requests are never closed mid-turn.
        while len(self.chats) >= self.config.sessions:
            idle = next((c for c in self.chats.values() if not c.lock.locked()), None)
            if idle is None:
                break
            del self.chats[idle.client.session.id]
            await self._close(idle)

        def refuse(approval: Approval) -> bool:
            """Record the blocked tool name and refuse non-interactive approval."""
            chat.refused = approval.name
            return False

        chat = Chat(Client(self.agent, approve=refuse))
        await chat.client.__aenter__()
        self.chats[chat.client.session.id] = chat
        return chat

    async def _close(self, chat: Chat) -> None:
        """Close the underlying SDK client session for ``chat``.

        Args:
            chat: Pooled ``Chat`` whose session resources should be released.
        """
        await chat.client.__aexit__(None, None, None)

    async def _send(
        self,
        chat: Chat,
        prompt: str,
        ctx: Context,
        attachments: Sequence[str] = (),
    ) -> Reply:
        """Execute ``prompt`` on ``chat`` under its lock and stream MCP progress.

        Args:
            chat: Target ``Chat`` session handling the prompt.
            prompt: User prompt text sent to the underlying ``Client``.
            ctx: MCP request context receiving incremental progress reports.
            attachments: Optional workspace file paths validated through the
                session sandbox and staged via the media pipeline.

        Returns:
            Formatted ``Reply`` summarizing the turn outcome and refusal/stop
            status.

        Raises:
            ToolError: If attachment ingestion or the agent run fails.
        """
        client, calls = chat.client, 0
        async with chat.lock:
            # Ensure any run left behind by a cancelled caller finishes unwinding first.
            await client.interrupt()
            chat.refused = ""
            payload: str | tuple[Any, ...] = prompt
            if attachments:
                try:
                    message = await build_user_message(
                        prompt, client.session, attachments, sandbox_check=True
                    )
                except Exception as error:
                    raise ToolError(
                        f"{type(error).__name__}: {error} (session_id: {client.session.id})"
                    ) from error
                payload = message.blocks
            completed = False
            try:
                async for event in client.send(payload):
                    if event.kind in (EventKind.TOOL_CALL, EventKind.CHILD_CALL):
                        calls += 1
                        await ctx.report_progress(calls, message=event.data.name)
                    elif event.kind is EventKind.END:
                        result = event.data
                        completed = True
            except RunError as error:
                raise ToolError(f"{error} (session_id: {client.session.id})") from error
            finally:
                if not completed:
                    await client.interrupt()
        stop = result.stop
        if stop == "declined":
            stop = f"{chat.refused} is not allowed by the configuration of this server"
        text = result.message.text if result.message else ""
        return Reply(session_id=client.session.id, text=text, stop=stop)
