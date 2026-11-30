"""Web application coordinator and per-chat ``Interface`` implementation.

Defines ``Chat`` (one agent session broadcast to any connected browser tabs
viewing it) and ``Web`` (the process-level coordinator managing active chats,
authenticated WebSocket pages, token generation, and server lifecycle).
"""

from __future__ import annotations

import asyncio
import copy
import secrets
import signal
import sys
from itertools import count
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from rich.text import Text

from agert.app.base import Interface
from agert.app.cli import theme
from agert.app.cli.render import model_name, new_console, title, tokens
from agert.core.model.schema import Usage
from agert.plugins.cli import Answer
from agert.utils.files.paths import short_path

from . import render
from .schema import SHORTCUTS, Entry, Pending
from .server import Server

if TYPE_CHECKING:
    from collections.abc import Coroutine, Sequence

    from rich.console import Console

    from agert.app.schema import Change
    from agert.configs.web import WebConfig
    from agert.core.message import ToolCallBlock, ToolResultBlock
    from agert.core.model.base import Model
    from agert.plugins.cli.base import Command
    from agert.plugins.cli.schema import Mode, Share
    from agert.plugins.media.schema import IngestedAttachment
    from agert.plugins.tool.schema import ToolResult

    from .server import Page

# Maximum character length for auto-derived chat titles.
TITLE_CHARS: int = 60


class Chat(Interface):
    """Interactive agent session mirrored to all browser pages currently viewing it.

    Subclasses ``agert.app.base.Interface`` to render transcript entries as HTML,
    push incremental state diffs over WebSocket, and hold the underlying agent
    session open in a dedicated background task so plugin context managers enter
    and exit on the same task.

    Attributes:
        shortcuts: Keybinding reference pairs advertised to connected pages.
        web: Owning ``Web`` coordinator tracking all chats and pages.
        id: Unique hexadecimal identifier for this chat instance.
        title: First line of the opening user prompt, truncated to ``TITLE_CHARS``.
        entries: Ordered list of rendered ``Entry`` items in this chat log.
        ids: Monotonically increasing integer generator for entry and prompt IDs.
        shown: Last serialized state dictionary broadcast to pages for diffing.
        holder: Background task keeping ``self.agent.session()`` open, or ``None``
            before ``open``.
        closed: Event set by ``close`` to tear down the session holder task.
        tasks: Active background tasks spawned by user submissions or commands.
        uploads: Active worker-thread futures writing uploaded media to disk.
    """

    shortcuts: tuple[tuple[str, str], ...] = SHORTCUTS

    def __init__(self, web: Web, cfg: WebConfig) -> None:
        """Initialize a chat interface with an isolated copy of ``cfg``.

        Args:
            web: Parent ``Web`` application instance.
            cfg: Web configuration cloned for this chat so per-chat commands
                (such as ``/model``) do not mutate sibling chats.
        """
        # Deep-copy config because slash commands mutate model settings per chat.
        super().__init__(copy.deepcopy(cfg))
        self.web: Web = web
        self.id: str = uuid4().hex
        self.title: str = ""
        self.entries: list[Entry] = []
        self.ids: count[int] = count(1)
        # Last state snapshot delivered to subscribed pages, keyed by state field.
        self.shown: dict[str, Any] = {}
        # Task holding the async session context open, and spawned input/command tasks.
        self.holder: asyncio.Task[None] | None = None
        self.closed: asyncio.Event = asyncio.Event()
        self.tasks: set[asyncio.Task[None]] = set()
        self.uploads: set[asyncio.Future[Any]] = set()

    async def open(self) -> None:
        """Start the session holder task and wait until the agent session is ready.

        Propagates any initialization error raised by ``self.agent.session()``
        before the chat is registered or shown to users.
        """
        opened = asyncio.get_running_loop().create_future()
        self.holder = asyncio.create_task(self._hold(opened))
        try:
            await asyncio.wait({self.holder, opened}, return_when=asyncio.FIRST_COMPLETED)
        except BaseException:
            if not opened.done():
                self.holder.cancel()
            try:
                await self.close()
            except BaseException:
                pass
            raise
        # If the holder exited before signaling ready, await it to re-raise the failure.
        if self.holder.done():
            await self.holder

    async def _hold(self, opened: asyncio.Future[None]) -> None:
        """Keep ``self.agent.session()`` entered on one task until ``self.closed`` fires.

        Plugins (for example MCP stdio clients) may require entering and exiting
        their async context managers within the same asyncio task.

        Args:
            opened: Future resolved once the session context has entered.
        """
        async with self.agent.session() as session:
            self.session = session
            opened.set_result(None)
            await self.closed.wait()
            await self._abandon()

    async def _abandon(self) -> None:
        """Cancel and await any active prompt or command tasks on chat shutdown."""
        tasks = {*self.tasks, *([self.work] if self.work is not None else [])}
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.wait(tasks)
        if self.uploads:
            await asyncio.wait(list(self.uploads))

    async def close(self) -> None:
        """Signal the session holder to exit and wait for task cleanup to finish."""
        self.closed.set()
        if self.holder is None:
            return
        waiter = asyncio.create_task(asyncio.wait({self.holder}))
        interrupted = False
        while not waiter.done():
            try:
                await asyncio.shield(waiter)
            except asyncio.CancelledError:
                interrupted = True
        if interrupted:
            if not self.holder.cancelled():
                self.holder.exception()
            raise asyncio.CancelledError
        await self.holder

    # Outbound page synchronization.

    @property
    def pages(self) -> list[Page]:
        """Return all currently connected browser pages viewing this chat.

        Returns:
            List of ``Page`` objects whose active chat is ``self``.
        """
        return [page for page in self.web.pages if page.chat is self]

    def send(self, kind: str, **data: Any) -> None:
        """Send a WebSocket event scoped to this chat to every viewing page.

        Args:
            kind: WebSocket message discriminator.
            **data: Additional event fields merged alongside ``chat=self.id``.
        """
        for page in self.pages:
            page.send(kind, chat=self.id, **data)

    def print(self, kind: str, html: str, text: str = "", message: bool = False) -> None:
        """Append a rendered ``Entry`` to the log and broadcast it to viewing pages.

        Args:
            kind: Entry presentation kind and CSS class modifier.
            html: Escaped HTML fragment for the entry body.
            text: Optional raw text preserved for copy actions.
            message: When ``True``, associates the entry with the next session
                message index so rewind commands can trim matching UI entries.
        """
        at = len(self.session.messages) if message else None
        entry = Entry(next(self.ids), kind, html, text, at)
        self.entries.append(entry)
        self.send("entry", entry=entry.to_dict())
        self.refresh()

    def refresh(self) -> None:
        """Broadcast changed status, live progress, or pending prompt fields to pages."""
        if self.pages:
            state = self.state()
            changed = {k: v for k, v in state.items() if self.shown.get(k) != v}
            self.shown = state
            if changed:
                self.send("state", **changed)
        self.web.refresh()

    def state(self) -> dict[str, Any]:
        """Build the current snapshot of mutable UI state for diffing.

        Returns:
            Dictionary containing ``status``, ``live``, and ``pending`` payloads.
        """
        return {
            "status": self._status(),
            "live": render.live(self.live) if self.live else None,
            "pending": self.pending.to_dict() if self.pending else None,
        }

    def _status(self) -> dict[str, Any]:
        """Collect model metadata, permission mode, context usage, and input queue.

        Returns:
            JSON-serializable status dictionary displayed in the composer footer
            and sidebar indicators.
        """
        model, details = self.agent.model, []
        if getattr(model, "thinking", None) is not None:
            details.append("thinking" if model.thinking else "no thinking")
        if getattr(model, "effort", None):
            details.append(f"{model.effort} effort")
        return {
            "model": model_name(model),
            "details": details,
            "directory": short_path(Path.cwd()),
            "mode": self.plugin.permission.effective_mode.value,
            "context": self.context,
            "limit": getattr(self.agent.context, "max_tokens", None),
            "working": self.working,
            "queue": [item or "[attachment]" for item in self.queue],
        }

    # User input and control handling.

    def _spawn(self, work: Coroutine[Any, Any, Any]) -> None:
        """Schedule ``work`` as a tracked task cleaned up on chat close.

        Args:
            work: Coroutine to execute asynchronously.
        """
        task = asyncio.create_task(work)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def _command(self, command: Command, args: str) -> None:
        """Execute a slash command and truncate UI entries if history rewound.

        Args:
            command: Resolved ``Command`` handler instance.
            args: Stripped argument string following the command name.
        """
        end, size = len(self.entries), len(self.session.messages)
        await super()._command(command, args)
        left = len(self.session.messages)
        if left >= size:
            return
        # Commands like /rewind shrink session.messages; drop entries bound to removed turns.
        gone = (i for i, e in enumerate(self.entries[:end]) if e.at is not None and e.at >= left)
        start = next(gone, end)
        self.send("cut", ids=[entry.id for entry in self.entries[start:end]])
        del self.entries[start:end]

    def answer(self, id: int, index: int | None) -> None:
        """Resolve a pending question or approval prompt from a browser action.

        Ignores stale responses whose ``id`` does not match the active prompt or
        where another tab has already resolved ``pending.answer``.

        Args:
            id: Target ``Pending.id`` supplied by the client.
            index: Selected zero-based option index, or ``None`` to dismiss with
                ``pending.escape``.
        """
        pending = self.pending
        # Guard against race conditions across multiple tabs or superseded prompts.
        if pending is None or pending.id != id or pending.answer.done():
            return
        if index is None:
            pending.answer.set_result(pending.escape)
        elif not isinstance(index, bool) and index in range(len(pending.options)):
            pending.answer.set_result(index)

    def set_mode(self, mode: Mode | str) -> None:
        """Update the permission mode for this chat and notify connected pages.

        Args:
            mode: Target permission ``Mode`` or mode name string.
        """
        self.plugin.permission.set_mode(mode)
        self.refresh()

    def _name(self, text: str) -> None:
        """Set the chat title from the first submitted user prompt if unset.

        Args:
            text: First user prompt text submitted to this chat.
        """
        if not self.title:
            line = text.strip().split("\n")[0]
            self.title = line if len(line) <= TITLE_CHARS else line[: TITLE_CHARS - 1] + "…"

    # Slash command output primitives required by Terminal.

    def say(self, text: str, error: bool = False) -> None:
        """Display a diagnostic or confirmation notice in the chat log.

        Args:
            text: Plain message string.
            error: Whether to render the notice with error styling.
        """
        self.print("notice", render.notice(text, "bad" if error else "muted"))

    def show(self, rows: Sequence[tuple[str, str]]) -> None:
        """Render a two-column key-value list (for example ``/help`` output).

        Args:
            rows: Sequence of ``(label, description)`` pairs.
        """
        self.print("rows", render.rows(rows))

    def chart(self, shares: Sequence[Share], free: int | None = None) -> None:
        """Render a context-usage bar and breakdown table in the chat log.

        Args:
            shares: Ordered context category ``Share`` segments.
            free: Optional remaining free token count.
        """
        self.print("chart", render.chart(shares, free))

    def code(self, text: str, language: str) -> None:
        """Render a syntax-highlighted code or diff entry in the chat log.

        Args:
            text: Code or diff body.
            language: Language identifier for Pygments lexing.
        """
        self.print("source", render.source(text, language))

    def fill(self, text: str, keep: bool = False) -> None:
        """Populate the prompt input box on connected browser pages.

        Args:
            text: Draft text to place in the composer.
            keep: When ``True``, avoids overwriting non-empty drafts already
                typed by the user.
        """
        self.send("fill", text=text, keep=keep)

    def exit(self, restart: bool = False) -> None:
        """Close or restart this chat asynchronously via the ``Web`` coordinator.

        Viewing pages automatically switch to another chat (or a new one when
        restarting); this chat's session remains alive if a fresh chat is opened.

        Args:
            restart: Whether to open a new chat and move viewing pages onto it
                instead of closing the current chat.
        """
        self.web.spawn(self.web.restart(self) if restart else self.web.close(self))

    # Agent lifecycle rendering hooks required by Interface / Follower.

    def _show_input(
        self,
        text: str,
        shell: bool = False,
        attachments: Sequence[IngestedAttachment] = (),
    ) -> None:
        """Record the user prompt entry and derive a chat title if needed.

        Args:
            text: Submitted user prompt or ``!`` shell command string.
            shell: When ``True``, omits binding the entry to ``session.messages``
                until the following user prompt carries its output.
            attachments: Staged ``IngestedAttachment`` objects attached to this
                prompt.
        """
        heading = text or (attachments[0].label if attachments else "")
        if heading:
            self._name(heading)
        self.print(
            "user",
            render.user(text, attachments=attachments, chat_id=self.id),
            text,
            message=not shell,
        )

    def _show_output(self, result: ToolResult) -> None:
        """Render the output of a user-initiated ``!`` shell command.

        Args:
            result: ``ToolResult`` returned by the shell execution helper.
        """
        self.print("notice", render.tool_result("bash", {}, result))

    def _show_thought(self, text: str, seconds: float) -> None:
        """Append a collapsible reasoning block to the chat log.

        Args:
            text: Accumulated thinking text.
            seconds: Reasoning duration in seconds.
        """
        self.print("thought", render.thought(text, seconds), message=True)

    def _show_reply(self, text: str, first: bool = True) -> None:
        """Append a rendered Markdown reply block to the chat log.

        Args:
            text: Assistant Markdown text fragment.
            first: Whether this is the initial block of the reply (shows dot marker).
        """
        self.print("assistant" if first else "more", render.prose(text), text, message=True)

    def _show_call(
        self,
        call: ToolCallBlock,
        result: ToolResultBlock | None = None,
        change: Change | None = None,
        children: Sequence[tuple[str, dict[str, Any]]] = (),
    ) -> None:
        """Append a tool call entry (in-progress interrupted or completed).

        Args:
            call: Tool invocation block.
            result: Final ``ToolResultBlock``, or ``None`` if interrupted before
                completion.
            change: Optional precomputed file diff for edit/write calls.
            children: Subagent child tool calls recorded during execution.
        """
        if result is None:
            self.print("call warn", render.tool_call(call.name, call.args), message=True)
            return
        html = render.call(call.name, call.args, result, change, children, chat_id=self.id)
        self.print("call bad" if result.is_error else "call good", html, message=True)

    def _show_notice(self, text: str, style: str) -> None:
        """Append a styled status notice (for example interruption or error).

        Args:
            text: Notice text.
            style: CSS tone modifier class.
        """
        self.print("notice", render.notice(text, style))

    def _show_end(self, seconds: float, usage: Usage) -> None:
        """Append the turn-completion timing and token summary bar.

        Args:
            seconds: Elapsed turn duration in seconds.
            usage: Token usage accumulated during the turn.
        """
        self.print("end", render.end(seconds, usage))

    def _give_back(self, text: str) -> None:
        """Restore an aborted prompt to the composer without clobbering newer drafts.

        Args:
            text: Original user prompt text to return to the input field.
        """
        self.fill(text, keep=True)

    # Interactive approval and choice prompt constructors.

    def _question(self, title: str, options: Sequence[str]) -> Pending:
        """Create a ``Pending`` choice prompt for slash commands such as ``/model``.

        Args:
            title: Prompt heading shown to the user.
            options: Selectable option labels.

        Returns:
            Web ``Pending`` object awaiting user resolution.
        """
        return Pending(id=next(self.ids), title=title, options=tuple(options))

    def _request(self, name: str, args: dict[str, Any], change: Change | None) -> Pending:
        """Create a ``Pending`` tool-approval prompt with diff or argument preview.

        Args:
            name: Tool name awaiting approval.
            args: Tool argument mapping.
            change: Optional file diff preview for file-modifying tools.

        Returns:
            Web ``Pending`` object ordered to match ``Answer`` enum indices.
        """
        return Pending(
            id=next(self.ids),
            title=title(name, args)[0],
            html=render.request(name, args, change),
            question="Do you want to proceed?",
            options=tuple(render.options(name)),
            escape=Answer.NO.value,
        )


class Web:
    """Process-level coordinator managing all active ``Chat`` sessions and ``Page`` clients.

    Owns the ``Server`` HTTP/WebSocket listener, generates the per-run bearer
    token printed at startup, tracks aggregate token usage and turn counts across
    closed chats, and synchronizes the sidebar chat list across connected tabs.

    Attributes:
        config: Base ``WebConfig`` cloned for each newly opened ``Chat``.
        console: ``Rich`` console used for startup banner and shutdown summary output.
        server: ``Server`` instance handling static files, media uploads, and WebSocket upgrades.
        token: Cryptographically random URL-safe bearer token authenticating
            WebSocket connections and HTTP media/auth endpoints.
        chats: Ordered mapping from chat ID to open ``Chat`` instances.
        pages: Set of currently connected and authenticated ``Page`` tabs.
        listed: Last chat-list payload broadcast to pages for change detection, or
            ``None`` before the first broadcast.
        tasks: Background tasks spawned for asynchronous chat restarts/closures.
        stopping: Whether server shutdown has begun so closing chats skip opening
            replacement sessions.
        usage: Cumulative ``Usage`` across all closed chats in this process.
        turns: Cumulative turn count across all closed chats in this process.
    """

    def __init__(self, cfg: WebConfig, console: Console | None = None) -> None:
        """Initialize the web coordinator, HTTP server, and session access token.

        Args:
            cfg: Top-level ``WebConfig`` specifying agent and bind settings.
            console: Optional ``Rich`` console for terminal startup/shutdown output.
        """
        self.config: WebConfig = cfg
        self.console: Console = console or new_console()
        self.server: Server = Server(self)
        # Fresh per-process secret token required by WebSocket clients to authenticate.
        self.token: str = secrets.token_urlsafe(24)
        self.chats: dict[str, Chat] = {}
        self.pages: set[Page] = set()
        self.listed: list[dict[str, Any]] | None = None
        self.tasks: set[asyncio.Task[None]] = set()
        self.stopping: bool = False
        self.usage: Usage
        self.turns: int
        self.usage, self.turns = Usage(), 0

    async def run(self) -> None:
        """Open the initial chat, start the HTTP server, and wait until signaled to stop."""
        stop, loop = asyncio.Event(), asyncio.get_running_loop()

        def leave() -> None:
            """Trigger graceful shutdown on first signal and restore default handlers."""
            stop.set()
            # Removing handlers ensures a second SIGINT/SIGTERM forces immediate exit.
            for number in (signal.SIGINT, signal.SIGTERM):
                loop.remove_signal_handler(number)

        for number in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(number, leave)
        try:
            # Open the first chat before printing the URL so bad agent configs fail immediately.
            chat = await self.new()
            host, port = self.config.host, self.config.port
            try:
                port = await self.server.start(host, port)
            except OSError as error:
                sys.exit(f"cannot listen on {host}:{port}: {error.strerror or error}")
            display_host = f"[{host}]" if ":" in host and not host.startswith("[") else host
            self._welcome(chat.agent.model, f"http://{display_host}:{port}/#token={self.token}")
            await stop.wait()
        finally:
            self.stopping = True
            for number in (signal.SIGINT, signal.SIGTERM):
                loop.remove_signal_handler(number)
            await self.server.stop()
            if pending := list(self.tasks):
                for task in pending:
                    task.cancel()
                await asyncio.gather(*pending, return_exceptions=True)
            ends = [self._end(chat) for chat in list(self.chats.values())]
            for error in await asyncio.gather(*ends, return_exceptions=True):
                if error is not None:
                    self.console.print(Text(f"  {type(error).__name__}: {error}", "bad"))
        self.console.print(Text(f"\n {theme.SPARK} {self.turns} turns · {tokens(self.usage)}", "muted"))

    def _welcome(self, model: Model, link: str) -> None:
        """Print the startup banner and authenticated browser URL to the terminal.

        Args:
            model: Active ``Model`` instance of the initial chat.
            link: Local HTTP URL containing the fragment bearer token.
        """
        self.console.print(
            Text.assemble(
                ("\n  AgeRT", "mark"), (f"  {model_name(model)} · {short_path(Path.cwd())}\n", "muted")
            )
        )
        self.console.print(Text(f"  {link}", "accent"), soft_wrap=True)
        self.console.print(
            Text("\n  The link lets in whoever has it. Press ctrl+c to stop.", "muted")
        )

    def spawn(self, work: Coroutine[Any, Any, Any]) -> None:
        """Run a background task and report any unexpected failure to all pages.

        Args:
            work: Coroutine to schedule on the running event loop.
        """
        task = asyncio.create_task(self._attempt(work))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def _attempt(self, work: Coroutine[Any, Any, Any]) -> None:
        """Await ``work`` and forward exceptions as toast errors to connected pages.

        Args:
            work: Coroutine executed by ``spawn``.
        """
        try:
            await work
        except Exception as error:
            for page in self.pages:
                page.send("error", text=f"{type(error).__name__}: {error}")

    async def new(self) -> Chat:
        """Return an existing idle empty chat, or open and register a new one.

        Reusing an untouched empty chat avoids spawning redundant agent sessions
        when users click "New chat" or reload before typing anything.

        Returns:
            Ready ``Chat`` instance with an active open session.
        """
        for chat in self.chats.values():
            if not chat.entries and not chat.working:
                return chat
        chat = Chat(self, self.config)
        await chat.open()
        self.chats[chat.id] = chat
        self.refresh()
        return chat

    async def restart(self, chat: Chat) -> None:
        """Move all pages currently viewing ``chat`` onto a fresh empty chat.

        Args:
            chat: Source ``Chat`` whose viewing pages should switch to a new chat.
        """
        if self.stopping:
            return
        following = await self.new()
        for page in chat.pages:
            page.show(following)

    async def close(self, chat: Chat) -> None:
        """Close ``chat``, accumulate its stats, and migrate its viewing pages.

        Args:
            chat: ``Chat`` instance to shut down and remove from ``self.chats``.
        """
        # Guard against concurrent close requests from two browser tabs at once.
        if self.chats.get(chat.id) is not chat:
            return
        try:
            await self._end(chat)
        finally:
            if self.stopping:
                return
            # Move orphaned pages to the newest remaining chat, or open one if none remain.
            following = next(reversed(self.chats.values()), None) or await self.new()
            self.refresh()
            for page in chat.pages:
                page.show(following)

    async def _end(self, chat: Chat) -> None:
        """Unregister ``chat``, add its session usage/turns, and close its session.

        Args:
            chat: Active ``Chat`` being torn down.
        """
        del self.chats[chat.id]
        self.usage, self.turns = self.usage + chat.session.usage, self.turns + chat.session.turn
        await chat.close()

    def refresh(self) -> None:
        """Broadcast the sidebar chat summary list to all pages when it changes."""
        listed = self.list()
        if listed != self.listed:
            self.listed = listed
            for page in self.pages:
                page.send("chats", chats=listed)

    def list(self) -> list[dict[str, Any]]:
        """Serialize the summary metadata of all open chats for the sidebar.

        Returns:
            List of dictionaries with ``id``, ``title``, ``working``, and
            ``asking`` keys ordered by chat creation.
        """
        return [
            {
                "id": chat.id,
                "title": chat.title,
                "working": chat.working,
                "asking": chat.pending is not None,
            }
            for chat in self.chats.values()
        ]
