"""HTTP static-asset server and authenticated WebSocket transport for ``agert.app.web``.

Defines ``Server`` (serving the single-page app shell and enforcing token
authentication on ``/ws``) and ``Page`` (bridging one connected browser tab with
the active ``Chat`` session via a bounded non-blocking outbox queue).
"""

from __future__ import annotations

import asyncio
import json
import secrets
from pathlib import Path
from typing import TYPE_CHECKING, Any

from aiohttp import WSMsgType, web

from agert.utils.files.paths import find_paths

from .schema import SHORTCUTS

if TYPE_CHECKING:
    from .app import Chat, Web

STATIC: Path = Path(__file__).parent / "static"
# Maximum seconds a newly connected WebSocket has to send its auth hello frame.
HELLO_SECONDS: int = 10
# Maximum queued outbound messages before a slow client is disconnected to resync.
OUTBOX: int = 2000
# Custom WebSocket close code signaling invalid or missing bearer token.
DENIED: int = 4401
# Strict security headers: disallow external scripts/styles/frames so rendered
# model output cannot execute untrusted code or be clickjacked.
HEADERS: dict[str, str] = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
        "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
    "Cache-Control": "no-cache",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


class Server:
    """``aiohttp`` HTTP server hosting static files and authenticated WebSockets.

    Static assets are served to any requester, whereas ``/ws`` upgrades require
    a constant-time token match against ``app.token`` within ``HELLO_SECONDS``.

    Attributes:
        app: Owning ``Web`` coordinator holding chats, active pages, and token.
        runner: Active ``web.AppRunner`` managing the server lifecycle, or
            ``None`` before ``start`` or after cleanup.
    """

    def __init__(self, app: Web) -> None:
        """Bind the server wrapper to its ``Web`` coordinator.

        Args:
            app: Owning ``Web`` application instance.
        """
        self.app: Web = app
        self.runner: web.AppRunner | None = None

    async def start(self, host: str, port: int) -> int:
        """Start listening for HTTP and WebSocket connections.

        Args:
            host: Network interface address to bind.
            port: TCP port to listen on (``0`` lets the OS choose an ephemeral port).

        Returns:
            Actual bound TCP port number.
        """
        site = web.Application()
        site.router.add_get("/", self._index)
        site.router.add_get("/ws", self._socket)
        site.router.add_static("/static", STATIC)
        site.on_response_prepare.append(self._prepare)
        self.runner = web.AppRunner(site, access_log=None, shutdown_timeout=1)
        await self.runner.setup()
        await web.TCPSite(self.runner, host, port).start()
        return self.runner.addresses[0][1]

    async def stop(self) -> None:
        """Close all active WebSocket pages and shut down the ``aiohttp`` runner."""
        # Snapshot pages before awaiting close since disconnects mutate app.pages.
        for page in list(self.app.pages):
            await page.socket.close()
        if self.runner is not None:
            await self.runner.cleanup()

    async def _prepare(self, request: web.Request, response: web.StreamResponse) -> None:
        """Attach security and caching headers to every outgoing HTTP response.

        Args:
            request: Incoming ``aiohttp`` request.
            response: Prepared ``aiohttp`` response whose headers are updated in place.
        """
        response.headers.update(HEADERS)

    async def _index(self, request: web.Request) -> web.FileResponse:
        """Serve the single-page web UI shell.

        Args:
            request: Incoming HTTP GET request for ``/``.

        Returns:
            File response pointing to ``static/index.html``.
        """
        return web.FileResponse(STATIC / "index.html")

    async def _socket(self, request: web.Request) -> web.WebSocketResponse:
        """Upgrade ``/ws``, authenticate the hello frame, and drive a ``Page`` loop.

        Args:
            request: Incoming HTTP WebSocket upgrade request.

        Returns:
            Closed ``WebSocketResponse`` once the client disconnects or is denied.
        """
        socket = web.WebSocketResponse(heartbeat=30, timeout=2)
        await socket.prepare(request)
        try:
            hello = await socket.receive_json(timeout=HELLO_SECONDS)
            token = str(hello["token"]).encode()
        except (asyncio.TimeoutError, KeyError, TypeError, ValueError):
            token = b""
        # Constant-time comparison prevents timing side channels on the session token.
        if not secrets.compare_digest(token, self.app.token.encode()):
            await socket.close(code=DENIED)
            return socket
        page = Page(self.app, socket)
        self.app.pages.add(page)
        try:
            await page.run(hello.get("chat"))
        finally:
            self.app.pages.discard(page)
        return socket


class Page:
    """Single authenticated browser tab bound to one active ``Chat`` at a time.

    Maintains a bounded outbound message queue drained by a background writer
    task so slow consumers never block chat event broadcast across other tabs.

    Attributes:
        app: Owning ``Web`` coordinator.
        socket: Authenticated ``WebSocketResponse`` for this browser tab.
        chat: Currently viewed ``Chat`` instance, or ``None`` before initial load.
        outbox: Bounded ``asyncio.Queue`` buffering outgoing JSON payloads.
    """

    def __init__(self, app: Web, socket: web.WebSocketResponse) -> None:
        """Initialize page state and its bounded outbound queue.

        Args:
            app: Owning ``Web`` coordinator.
            socket: Accepted and authenticated ``WebSocketResponse``.
        """
        self.app: Web = app
        self.socket: web.WebSocketResponse = socket
        self.chat: Chat | None = None
        self.outbox: asyncio.Queue[dict[str, Any]] = asyncio.Queue(OUTBOX)

    async def run(self, chat: str | None) -> None:
        """Send initial state, attach to ``chat``, and dispatch incoming messages.

        Args:
            chat: Optional preferred chat ID from the client's hello frame.
        """
        writer = asyncio.create_task(self._write())
        try:
            self.send("chats", chats=self.app.list())
            await self._open(chat)
            async for message in self.socket:
                if message.type is WSMsgType.TEXT:
                    try:
                        payload = json.loads(message.data)
                    except ValueError as error:
                        self.send("error", text=f"{type(error).__name__}: {error}")
                        continue
                    await self._receive(payload)
        finally:
            writer.cancel()

    def send(self, kind: str, **data: Any) -> None:
        """Enqueue an outbound JSON event or drop slow clients on overflow.

        Args:
            kind: WebSocket message discriminator stored under ``"type"``.
            **data: Additional JSON-serializable payload fields.
        """
        if self.outbox.full():
            # Close slow consumers so they reconnect and receive a clean full snapshot.
            self.app.spawn(self.socket.close())
        else:
            self.outbox.put_nowait({"type": kind, **data})

    async def _write(self) -> None:
        """Drain ``self.outbox`` and transmit JSON frames over ``self.socket``."""
        try:
            while True:
                await self.socket.send_json(await self.outbox.get())
        except ConnectionError:
            # Let the reader loop in run() tear down the page on disconnect.
            pass

    def show(self, chat: Chat) -> None:
        """Switch this page to ``chat`` and send a full transcript/state snapshot.

        Args:
            chat: Target ``Chat`` session to display in this tab.
        """
        # Refresh any already-attached viewers and capture the baseline state
        # before attaching this page so it gets the full snapshot first, not a diff.
        chat.refresh()
        state = chat.state()
        chat.shown = state
        self.chat = chat
        self.send(
            "chat",
            chat=chat.id,
            entries=[entry.to_dict() for entry in chat.entries],
            state=state,
            commands=[
                {"name": name, "usage": command.usage, "description": command.description}
                for name, command in chat.plugin.commands.items()
            ],
            shortcuts=SHORTCUTS,
        )

    async def _open(self, id: Any) -> None:
        """Open chat ``id``, falling back to the most recent or a newly created chat.

        Args:
            id: Requested chat identifier, or ``None``.
        """
        chat = (
            self.app.chats.get(id) if isinstance(id, str) else None
        ) or next(reversed(self.app.chats.values()), None)
        self.show(chat or await self.app.new())

    async def _receive(self, data: Any) -> None:
        """Handle a single parsed JSON command frame received from the browser.

        Args:
            data: Decoded JSON object containing at least ``"type"`` and payload args.
        """
        try:
            if not isinstance(data, dict):
                raise TypeError("command payload must be a JSON object")
            kind = data["type"]
            chat_id = data.get("chat")
            chat = self.app.chats.get(chat_id) if isinstance(chat_id, str) else None
            if kind == "new":
                self.show(await self.app.new())
            elif kind == "open":
                await self._open(data["chat"])
            elif kind == "paths":
                # Offload filesystem directory scanning to a worker thread to keep the loop responsive.
                paths = await asyncio.to_thread(find_paths, data["word"])
                self.send("paths", word=data["word"], paths=paths)
            elif chat is None:
                self.send("error", text="This chat is closed.")
            elif kind == "close":
                await self.app.close(chat)
            elif kind == "submit":
                chat.submit(data["text"])
            elif kind == "interrupt":
                chat.interrupt()
            elif kind == "answer":
                chat.answer(data["id"], data["index"])
            elif kind == "mode":
                chat.set_mode(data["mode"])
        except Exception as error:
            self.send("error", text=f"{type(error).__name__}: {error}")
