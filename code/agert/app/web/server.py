"""HTTP static-asset, media-upload, and authenticated WebSocket transport for ``agert.app.web``.

Defines ``Server`` (serving the single-page app shell, authenticated ``/auth``,
``/upload``, and ``/media`` endpoints, and token-authenticated ``/ws`` upgrades)
and ``Page`` (bridging one connected browser tab with the active ``Chat``
session via a bounded non-blocking outbox queue).
"""

from __future__ import annotations

import asyncio
import json
import secrets
from pathlib import Path
from typing import TYPE_CHECKING, Any

from aiohttp import WSMsgType, web

from agert.plugins.media import MediaStore, parse_media_uri
from agert.plugins.media.ingest import get_policy
from agert.plugins.media.store import store_put
from agert.utils.files.paths import find_paths, safe_filename
from agert.utils.media import (
    SAFE_INLINE_IMAGE_MIMES,
    classify_media,
    detect_mime,
    is_rich_attachment,
    sniff_mime,
)
from agert.utils.text.formatting import format_bytes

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
# Name of the HttpOnly session cookie authorizing same-origin /media <img> loads.
COOKIE: str = "agert_token"
# Hard upper request-body cap passed to aiohttp; per-chat policy enforces exact limits.
MAX_BODY: int = 128 * 1024 * 1024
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
    """``aiohttp`` HTTP server hosting static assets, media endpoints, and WebSockets.

    Static shell assets are served to any requester, whereas ``/ws`` upgrades,
    ``POST /auth``, ``POST /upload``, and ``GET /media/{chat_id}/{media_id}``
    require constant-time token authentication against ``app.token``.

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
        site = web.Application(client_max_size=MAX_BODY)
        site.router.add_get("/", self._index)
        site.router.add_get("/ws", self._socket)
        site.router.add_post("/auth", self._auth)
        site.router.add_post("/upload", self._upload)
        site.router.add_get("/media/{chat_id}/{media_id}", self._media)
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

    def _check_token(self, candidate: str) -> bool:
        """Verify ``candidate`` against ``self.app.token`` in constant time.

        Args:
            candidate: Raw token string presented by a client request.

        Returns:
            ``True`` when ``candidate`` is non-empty and matches ``self.app.token``.
        """
        return bool(candidate) and secrets.compare_digest(
            candidate.encode("utf-8"), self.app.token.encode("utf-8")
        )

    def _bearer_token(self, request: web.Request) -> str:
        """Extract a Bearer token from the ``Authorization`` HTTP header.

        Args:
            request: Incoming aiohttp HTTP request.

        Returns:
            Stripped token string, or ``""`` if no Bearer header is present.
        """
        header = request.headers.get("Authorization", "")
        scheme, _, value = header.partition(" ")
        return value.strip() if scheme.lower() == "bearer" else ""

    def _authorized(self, request: web.Request, *, allow_cookie: bool = False) -> bool:
        """Return ``True`` when the request carries a valid bearer header (or cookie).

        Args:
            request: Incoming aiohttp HTTP request.
            allow_cookie: Whether to accept the ``HttpOnly`` session cookie in
                addition to the ``Authorization: Bearer`` header (enabled only
                for read-only ``GET /media/...`` thumbnail loads).

        Returns:
            ``True`` if the request is authenticated, else ``False``.
        """
        if self._check_token(self._bearer_token(request)):
            return True
        if allow_cookie:
            cookie = request.cookies.get(COOKIE, "")
            return self._check_token(cookie)
        return False

    async def _auth(self, request: web.Request) -> web.Response:
        """Exchange a valid Bearer token for an ``HttpOnly; SameSite=Strict`` cookie.

        Enables same-origin ``<img src="/media/...">`` previews under the strict
        ``img-src 'self'`` CSP without placing credentials in URLs.

        Args:
            request: Incoming ``POST /auth`` request bearing an ``Authorization``
                header.

        Returns:
            Empty ``204`` response setting the session cookie, or ``401`` JSON
            error when unauthorized.
        """
        if not self._authorized(request, allow_cookie=False):
            return web.json_response({"error": "unauthorized"}, status=401)
        response = web.Response(status=204)
        response.set_cookie(
            COOKIE,
            self.app.token,
            httponly=True,
            samesite="Strict",
            path="/",
        )
        return response

    async def _upload(self, request: web.Request) -> web.Response:
        """Accept an authenticated multipart file upload and persist it in ``MediaStore``.

        Streams multipart chunks while enforcing ``policy.max_attachment_bytes``,
        sniffs MIME types off the event loop, restricts uploads to rich media
        and supported document formats, and re-verifies chat liveness before
        writing to avoid recreating a closed chat's temporary store directory.

        Args:
            request: Incoming ``POST /upload?chat=<id>`` multipart request.

        Returns:
            JSON response describing the stored ``MediaRef`` and preview URL, or
            an HTTP error status (``400``, ``401``, ``404``, or ``413``).
        """
        if not self._authorized(request, allow_cookie=False):
            return web.json_response({"error": "unauthorized"}, status=401)

        chat_id = request.query.get("chat", "")
        chat = self.app.chats.get(chat_id)
        if chat is None:
            return web.json_response({"error": "chat not found"}, status=404)

        store = chat.session.resources.get("media")
        if store is None:
            return web.json_response(
                {"error": "this agent does not have the media plugin configured"}, status=400
            )
        policy = get_policy(chat.session)

        try:
            reader = await request.multipart()
            field = None
            while (part := await reader.next()) is not None:
                if part.name == "file":
                    field = part
                    break
            if field is None:
                return web.json_response({"error": "missing 'file' upload field"}, status=400)

            # Strip any client-supplied directory prefix before storing the display filename.
            raw = (field.filename or "upload").replace("\\", "/").rsplit("/", 1)[-1]
            candidate_name = Path(raw).name
            filename = (
                "upload"
                if not candidate_name or candidate_name in (".", "..")
                else candidate_name
            )
            content_type = field.headers.get("Content-Type", "")
            # Stream chunks and abort early once the per-chat attachment size limit is exceeded.
            chunks = bytearray()
            while True:
                chunk = await field.read_chunk(65536)
                if not chunk:
                    break
                chunks.extend(chunk)
                if len(chunks) > policy.max_attachment_bytes:
                    return web.json_response(
                        {
                            "error": (
                                f"file exceeds maximum attachment size "
                                f"({format_bytes(policy.max_attachment_bytes)})"
                            )
                        },
                        status=413,
                    )
        except web.HTTPException:
            raise
        except Exception as error:
            return web.json_response({"error": f"invalid multipart upload: {error}"}, status=400)

        if not chunks:
            return web.json_response({"error": "uploaded file is empty"}, status=400)

        data = bytes(chunks)
        mime = await asyncio.to_thread(detect_mime, data, name=filename, hint=content_type)
        if not is_rich_attachment(name=filename, mime=mime):
            return web.json_response(
                {
                    "error": (
                        "Only images, videos, PDF, and Office documents (.docx, .pptx, .xlsx) "
                        "can be uploaded; reference workspace code/text files with @path."
                    )
                },
                status=400,
            )

        # Re-check chat liveness after reading chunks and track the worker write
        # on chat.uploads so chat teardown waits before deleting temporary stores.
        if self.app.chats.get(chat_id) is not chat or chat.closed.is_set():
            return web.json_response({"error": "chat not found"}, status=404)

        saving = asyncio.get_running_loop().run_in_executor(
            None, lambda: store_put(store, data, mime, name=filename)
        )
        chat.uploads.add(saving)
        saving.add_done_callback(chat.uploads.discard)
        ref = await saving
        if self.app.chats.get(chat_id) is not chat or chat.closed.is_set():
            return web.json_response({"error": "chat not found"}, status=404)
        kind = classify_media(ref.mime, filename)
        inline = (
            ref.mime in SAFE_INLINE_IMAGE_MIMES
            and sniff_mime(data[:64]) in SAFE_INLINE_IMAGE_MIMES
        )
        return web.json_response(
            {
                "id": ref.id,
                "uri": ref.uri,
                "mime": ref.mime,
                "name": ref.name or filename,
                "size": len(data),
                "kind": kind,
                "inline": inline,
                "preview_url": f"media/{chat.id}/{ref.id}",
            }
        )

    async def _media(self, request: web.Request) -> web.StreamResponse:
        """Serve an authenticated media blob belonging to an active chat session.

        Args:
            request: Incoming ``GET /media/{chat_id}/{media_id}`` request
                authenticated via Bearer header or ``HttpOnly`` session cookie.

        Returns:
            Binary response served inline only for magic-byte-verified raster
            images, or as a forced ``application/octet-stream`` attachment
            otherwise.
        """
        if not self._authorized(request, allow_cookie=True):
            return web.Response(status=401, text="Unauthorized")

        chat_id = request.match_info["chat_id"]
        media_id = request.match_info["media_id"]
        chat = self.app.chats.get(chat_id)
        if chat is None:
            return web.Response(status=404, text="Not found")

        store = chat.session.resources.get("media")
        if store is None:
            return web.Response(status=404, text="Not found")

        def _load() -> tuple[bytes, str, str]:
            """Read raw bytes, MIME type, and original filename off the event loop."""
            if isinstance(store, MediaStore):
                ref = store.stat(media_id)
                return store.get(media_id), ref.mime, ref.name
            raw = store.get(media_id)
            return raw, detect_mime(raw), media_id

        try:
            data, mime, name = await asyncio.to_thread(_load)
        except ValueError:
            return web.Response(status=400, text="Invalid media id")
        except FileNotFoundError:
            return web.Response(status=404, text="Not found")

        # Only verified raster images are served inline; everything else downloads
        # as an attachment so spoofed HTML/SVG/active payloads cannot render inline.
        sniffed = sniff_mime(data[:64])
        if mime in SAFE_INLINE_IMAGE_MIMES and sniffed in SAFE_INLINE_IMAGE_MIMES:
            disposition = "inline"
            content_type = sniffed
        else:
            safe = safe_filename(name or media_id, media_id)
            disposition = f'attachment; filename="{safe}"'
            content_type = "application/octet-stream"

        return web.Response(
            body=data,
            headers={
                "Content-Type": content_type,
                "Content-Disposition": disposition,
            },
        )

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
        if self.app.stopping:
            await socket.close()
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
            await asyncio.gather(writer, return_exceptions=True)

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
        except (ConnectionError, RuntimeError):
            # Let the reader loop in run() tear down the page on disconnect.
            pass

    def show(self, chat: Chat) -> None:
        """Switch this page to ``chat`` and send a full transcript/state snapshot.

        Args:
            chat: Target ``Chat`` session to display in this tab.
        """
        # Detach this page first, then refresh any other attached viewers so this
        # page receives the full chat snapshot ahead of incremental state diffs.
        self.chat = None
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
                word = data["word"]
                if not isinstance(word, str):
                    raise TypeError("paths word must be a string")
                # Offload filesystem directory scanning to a worker thread to keep the loop responsive.
                paths = await asyncio.to_thread(find_paths, word)
                self.send("paths", word=word, paths=paths)
            elif chat is None:
                self.send("error", text="This chat is closed.")
            elif kind == "close":
                await self.app.close(chat)
            elif kind == "submit":
                text = data.get("text", "")
                if not isinstance(text, str):
                    raise TypeError("submit text must be a string")
                items = data.get("attachments") or ()
                if not isinstance(items, (list, tuple)):
                    raise TypeError("submit attachments must be a list of media:// URIs")
                validated: list[str] = []
                if items:
                    # Restrict WebSocket submissions to pre-uploaded media:// URIs that exist
                    # in this chat's store so clients cannot read arbitrary local paths.
                    store = chat.session.resources.get("media")
                    if store is None:
                        raise ValueError("this agent does not have the media plugin configured")
                    for uri in items:
                        if not isinstance(uri, str):
                            raise TypeError("attachment entries must be media:// URI strings")
                        media_id = parse_media_uri(uri)
                        if media_id is None:
                            raise ValueError(f"invalid attachment URI: {uri!r}")
                        if isinstance(store, MediaStore) and not await asyncio.to_thread(store.exists, media_id):
                            raise FileNotFoundError(f"attachment not found: {uri}")
                        validated.append(uri)
                if chat.closed.is_set():
                    self.send("error", text="This chat is closed.")
                elif text.strip() or validated:
                    chat.submit(text, attachments=validated)
            elif kind == "interrupt":
                chat.interrupt()
            elif kind == "answer":
                chat.answer(data["id"], data["index"])
            elif kind == "mode":
                chat.set_mode(data["mode"])
        except Exception as error:
            self.send("error", text=f"{type(error).__name__}: {error}")
