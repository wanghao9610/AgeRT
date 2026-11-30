"""Session plugin and adaptive request-time hook for stored media assets."""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from dataclasses import replace
import tempfile
from typing import TYPE_CHECKING, Any

from agert.core.hook import Hook, HookPoint
from agert.core.message import MediaBlock, Message, TextBlock, ToolResultBlock
from agert.core.plugin import Plugin
from agert.core.registry import HOOKS, PLUGINS
from agert.utils.media.images import prepare_image_for_model
from agert.utils.media.videos import extract_video_frames
from agert.utils.network.urls import data_url

from .schema import MediaPolicy
from .store import SCHEME, MediaStore, parse_media_uri

if TYPE_CHECKING:
    import os
    from collections.abc import Sequence

    from agert.core.message.base import Block
    from agert.core.model.schema import ModelRequest
    from agert.core.session.base import Session

    from .base import Media

# Maximum entries retained in MediaHook's per-session LRU preprocessing cache.
_CACHE_LIMIT: int = 64


@PLUGINS.register("media")
class MediaPlugin(Plugin):
    """Plugin provisioning a ``MediaStore``, ``MediaPolicy``, and ``MediaHook``.

    During ``setup``, the store is registered at ``session.resources["media"]``
    and the policy at ``session.resources["media_policy"]``. When ``root`` is
    omitted (the default), a per-session temporary directory is created and
    removed in ``close`` so uploads never pollute the user's workspace. When
    ``root`` is configured, blobs persist across sessions for replay/resume.

    Attributes:
        root: Optional persistent filesystem directory backing ``MediaStore``.
        policy: ``MediaPolicy`` governing image resizing, video fallback, and
            staged attachment expansion.
    """

    def __init__(
        self,
        root: str | os.PathLike[str] | None = None,
        *,
        max_image_edge: int = 2048,
        max_frame_edge: int = 1280,
        max_video_bytes: int = 20 * 1024 * 1024,
        inline_video_seconds: float = 30.0,
        video_frames: int = 8,
        inline_doc_pages: int = 5,
        inline_doc_chars: int = 12000,
        max_attachment_bytes: int = 100 * 1024 * 1024,
    ) -> None:
        """Configure the media plugin with optional persistence root and policy.

        Args:
            root: Optional persistent directory backing ``MediaStore``; ``None``
                or an empty string creates a session-scoped temporary directory.
            max_image_edge: Longest-side pixel cap applied to images sent to
                models.
            max_frame_edge: Longest-side pixel cap applied to extracted video
                frames.
            max_video_bytes: Maximum raw video byte length eligible for native
                ``video_url`` delivery before falling back to sampled frames.
            inline_video_seconds: Duration threshold (seconds) for direct native
                video injection versus overview frames.
            video_frames: Default frame count for video overview and fallback
                sampling.
            inline_doc_pages: Maximum unit (page/slide/sheet) count expanded
                inline for attached documents.
            inline_doc_chars: Maximum extracted character count expanded inline
                for attached documents.
            max_attachment_bytes: Upper byte limit accepted for any single
                attached or uploaded file.
        """
        self.root: str | os.PathLike[str] | None = root or None
        self.policy: MediaPolicy = MediaPolicy(
            max_image_edge=max_image_edge,
            max_frame_edge=max_frame_edge,
            max_video_bytes=max_video_bytes,
            inline_video_seconds=inline_video_seconds,
            video_frames=video_frames,
            inline_doc_pages=inline_doc_pages,
            inline_doc_chars=inline_doc_chars,
            max_attachment_bytes=max_attachment_bytes,
        )
        self._tempdir: tempfile.TemporaryDirectory[str] | None = None

    async def setup(self, session: Session) -> None:
        """Attach ``MediaStore``, ``MediaPolicy``, and ``MediaHook`` to ``session``.

        Args:
            session: Active ``Session`` receiving the ``"media"`` store,
                ``"media_policy"``, and request-time ``MediaHook``.
        """
        # Child subagent sessions inherit the parent's media store so media://
        # references remain valid without transferring temp-dir ownership.
        existing = session.resources.get("media")
        if existing is not None:
            store = existing
            self._tempdir = None
        elif self.root is not None:
            store = MediaStore(self.root)
            self._tempdir = None
            session.resources["media"] = store
        else:
            self._tempdir = tempfile.TemporaryDirectory(
                prefix="agert-media-", ignore_cleanup_errors=True
            )
            store = MediaStore(self._tempdir.name)
            session.resources["media"] = store

        policy = session.resources.setdefault("media_policy", self.policy)
        session.hooks.add(MediaHook(store, policy), priority=100)

    async def close(self) -> None:
        """Remove the session-scoped temporary media directory if owned."""
        if self._tempdir is not None:
            self._tempdir.cleanup()
            self._tempdir = None


@HOOKS.register("media")
class MediaHook(Hook):
    """Hook that resolves ``media://`` URIs into model-ready inline payloads.

    Rewrites occur ephemerally on outgoing ``ModelRequest`` objects at
    ``BEFORE_SUMMARY`` and ``BEFORE_MODEL`` while keeping persisted session
    history compact:

    - Images are downscaled on the fly to ``policy.max_image_edge`` (leaving
      stored originals intact for lossless ``read_image`` crops).
    - Videos are sent natively as base64 ``data:`` URLs only when the target
      model declares ``"video"`` in ``media_kinds`` and raw bytes do not exceed
      ``policy.max_video_bytes``; otherwise they are automatically expanded into
      timestamped JPEG frames.
    - External ``http(s)://`` and pre-encoded ``data:`` URLs pass through
      untouched.

    Attributes:
        points: Lifecycle points at which stored media references are expanded.
        store: Backing ``Media`` store used to fetch raw attachment bytes.
        policy: ``MediaPolicy`` governing image resizing and video fallback.
    """

    points: tuple[HookPoint, ...] = (HookPoint.BEFORE_SUMMARY, HookPoint.BEFORE_MODEL)

    def __init__(self, store: Media, policy: MediaPolicy | None = None) -> None:
        """Initialize the hook with its backing ``Media`` store and policy.

        Args:
            store: Store providing ``get(media_id)`` for ``media://`` blocks.
            policy: Optional ``MediaPolicy`` controlling resizing and video
                fallback limits; defaults to ``MediaPolicy()``.
        """
        self.store: Media = store
        self.policy: MediaPolicy = policy or MediaPolicy()
        # Small LRU cache avoiding repeated image resizing or video decoding across turns.
        self._cache: OrderedDict[tuple[Any, ...], Any] = OrderedDict()

    async def on(
        self, point: HookPoint, session: Session, request: ModelRequest
    ) -> ModelRequest:
        """Expand stored ``media://`` blocks across all messages in ``request``.

        Args:
            point: Current lifecycle point (``BEFORE_SUMMARY`` or
                ``BEFORE_MODEL``).
            session: Active ``Session`` whose model declares supported
                ``media_kinds``.
            request: Outgoing ``ModelRequest`` whose messages may reference
                stored media.

        Returns:
            Copy of ``request`` with ``media://`` blocks replaced by inline
            payloads or fallback frames/notices.
        """
        media_kinds = tuple(getattr(session.model, "media_kinds", ("image",)))
        messages = await asyncio.to_thread(self._expand_messages, request.messages, media_kinds)
        return replace(request, messages=messages)

    def _expand_messages(
        self, messages: Sequence[Message], media_kinds: tuple[str, ...]
    ) -> tuple[Message, ...]:
        """Expand all messages synchronously (invoked inside a worker thread).

        Args:
            messages: Outgoing conversation messages from ``ModelRequest``.
            media_kinds: Media categories accepted natively by the target model.

        Returns:
            Tuple of rewritten ``Message`` objects with ``media://`` resolved.
        """
        out: list[Message] = []
        for message in messages:
            expanded = self._expand_blocks(message.blocks, media_kinds, in_tool=False)
            out.append(Message(message.role, expanded))
        return tuple(out)

    def _expand_blocks(
        self, blocks: Sequence[Block], media_kinds: tuple[str, ...], *, in_tool: bool
    ) -> list[Block]:
        """Recursively expand ``media://`` blocks, allowing 1-to-many video fallback.

        Args:
            blocks: Sequence of content blocks to inspect and rewrite.
            media_kinds: Media categories accepted natively by the target model.
            in_tool: Whether ``blocks`` belong to a ``ToolResultBlock``.

        Returns:
            Expanded list of content blocks ready for model serialization.
        """
        out: list[Block] = []
        for block in blocks:
            if isinstance(block, ToolResultBlock):
                nested = self._expand_blocks(block.blocks, media_kinds, in_tool=True)
                out.append(replace(block, blocks=nested))
            elif isinstance(block, MediaBlock) and block.uri.startswith(SCHEME):
                out.extend(self._load_media(block, media_kinds, in_tool=in_tool))
            else:
                out.append(block)
        return out

    def _cache_get(self, key: tuple[Any, ...]) -> Any:
        """Fetch ``key`` from the bounded LRU cache and mark it most-recent.

        Args:
            key: Composite cache key identifying the media ID and parameters.

        Returns:
            Cached payload when present, otherwise ``None``.
        """
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        return None

    def _cache_set(self, key: tuple[Any, ...], value: Any) -> None:
        """Insert or update ``key`` in the LRU cache, evicting oldest entries.

        Args:
            key: Composite cache key identifying the media ID and parameters.
            value: Preprocessed payload to cache.
        """
        self._cache[key] = value
        self._cache.move_to_end(key)
        while len(self._cache) > _CACHE_LIMIT:
            self._cache.popitem(last=False)

    def _load_media(
        self, block: MediaBlock, media_kinds: tuple[str, ...], *, in_tool: bool
    ) -> list[Block]:
        """Resolve one store-backed ``MediaBlock`` for ``media_kinds``.

        Args:
            block: Store-backed ``MediaBlock`` whose URI starts with ``media://``.
            media_kinds: Media categories accepted natively by the target model.
            in_tool: Whether ``block`` resides inside a ``ToolResultBlock``;
                determines whether frame captions are carried in ``meta`` so
                model encoders keep them paired with hoisted tool media.

        Returns:
            One or more replacement blocks (inline ``MediaBlock`` payloads,
            expanded video frames, or graceful ``TextBlock`` fallback notices).
        """
        media_id = parse_media_uri(block.uri) or block.id or ""
        kind = block.mime.partition("/")[0]

        if kind == "image":
            if "image" not in media_kinds:
                return [
                    TextBlock(
                        f"[Image attachment ({block.mime}, {block.uri}) cannot be sent directly to this model]\n"
                    )
                ]
            # Honor per-block max_edge overrides (e.g., cropped details) above 64 px.
            edge = block.meta.get("max_edge")
            max_edge = (
                int(edge)
                if not isinstance(edge, bool) and isinstance(edge, (int, float)) and edge >= 64
                else self.policy.max_image_edge
            )
            key = ("image", media_id, max_edge)
            cached = self._cache_get(key)
            if cached is None:
                try:
                    raw = self.store.get(media_id)
                except (FileNotFoundError, ValueError, OSError):
                    return [
                        TextBlock(
                            f"[Image {block.uri} is no longer available in the media store]\n"
                        )
                    ]
                try:
                    prepared, mime, _ = prepare_image_for_model(
                        raw, block.mime, max_edge=max_edge
                    )
                except Exception:
                    # Fall back to original bytes if decoding/re-encoding fails.
                    prepared, mime = raw, block.mime
                url = data_url(prepared, mime)
                cached = (mime, url)
                self._cache_set(key, cached)
            mime, url = cached
            return [replace(block, mime=mime, uri=url)]

        if kind == "video":
            forced = bool(block.meta.get("force_frames"))
            raw: bytes | None = None
            if "video" in media_kinds and not forced:
                if isinstance(self.store, MediaStore):
                    # Check file size on disk first to avoid reading huge videos into RAM.
                    try:
                        size = self.store.stat(media_id).size
                        if size <= self.policy.max_video_bytes:
                            raw = self.store.get(media_id)
                    except (FileNotFoundError, ValueError, OSError):
                        return [
                            TextBlock(
                                f"[Video {block.uri} is no longer available in the media store]\n"
                            )
                        ]
                else:
                    try:
                        raw = self.store.get(media_id)
                    except (FileNotFoundError, ValueError, OSError):
                        return [
                            TextBlock(
                                f"[Video {block.uri} is no longer available in the media store]\n"
                            )
                        ]
                    if len(raw) > self.policy.max_video_bytes:
                        # Keep raw for frame extraction below, do not send natively.
                        pass
                if raw is not None and len(raw) <= self.policy.max_video_bytes:
                    url = data_url(raw, block.mime)
                    return [replace(block, uri=url)]

            if "image" not in media_kinds:
                return [
                    TextBlock(
                        f"[Video attachment ({block.mime}, {block.uri}) cannot be sent directly to this model]\n"
                    )
                ]

            # Fallback to timestamped JPEG frames for non-video backends or oversized videos.
            key = ("video_frames", media_id, self.policy.video_frames, self.policy.max_frame_edge)
            cached = self._cache_get(key)
            if cached is None:
                try:
                    if isinstance(self.store, MediaStore):
                        source: Any = self.store.path(media_id)
                    else:
                        source = raw if raw is not None else self.store.get(media_id)
                except (FileNotFoundError, ValueError, OSError):
                    return [
                        TextBlock(
                            f"[Video {block.uri} is no longer available in the media store]\n"
                        )
                    ]
                try:
                    meta, sampled = extract_video_frames(
                        source,
                        num_frames=self.policy.video_frames,
                        max_frames=max(self.policy.video_frames, 12),
                        max_edge=self.policy.max_frame_edge,
                    )
                    frames = [
                        (
                            frame.timestamp,
                            frame.width,
                            frame.height,
                            data_url(frame.data, frame.mime),
                        )
                        for frame in sampled
                    ]
                    cached = ("ok", meta, frames)
                except (RuntimeError, ValueError) as error:
                    cached = ("err", str(error))
                self._cache_set(key, cached)

            if cached[0] == "err":
                return [
                    TextBlock(
                        f"[Video {block.uri} cannot be sent natively to this model and "
                        f"frame extraction failed: {cached[1]}]\n"
                    )
                ]

            _, meta, frames = cached
            if forced:
                reason = "frame extraction requested"
            elif "video" in media_kinds:
                reason = "video exceeds native size limit"
            else:
                reason = "model does not accept native video_url"
            dur = f"{meta.duration:.1f}s" if meta.duration > 0 else "unknown duration"
            out: list[Block] = [
                TextBlock(
                    f"[Video {block.uri} ({dur}, {meta.width}x{meta.height}) converted to "
                    f"{len(frames)} frames ({reason}); use read_video for specific time ranges]\n"
                )
            ]
            for idx, (ts, w, h, url) in enumerate(frames, start=1):
                caption = f"[Video frame {idx}/{len(frames)} at {ts:.2f}s]"
                # Inside tool results, Chat/Responses hoist MediaBlocks to a follow-up user
                # message, so attach caption via meta to keep timestamp labels paired with frames.
                if not in_tool:
                    out.append(TextBlock(caption))
                out.append(
                    MediaBlock(
                        f"{media_id}:frame{idx}",
                        url,
                        "image/jpeg",
                        meta={
                            "timestamp": ts,
                            "width": w,
                            "height": h,
                            **({"caption": caption} if in_tool else {}),
                        },
                    )
                )
            return out

        # Replace unsupported modalities (e.g., audio or raw documents) with an explicit note.
        if kind not in media_kinds:
            if kind == "audio":
                return [
                    TextBlock(
                        f"[Audio attachment ({block.mime}, {block.uri}) cannot be sent directly to this model]\n"
                    )
                ]
            return [
                TextBlock(
                    f"[Stored attachment ({block.mime}, {block.uri}) cannot be sent inline to this model; "
                    f"use read_document to inspect document files]\n"
                )
            ]

        try:
            url = data_url(self.store.get(media_id), block.mime)
        except (FileNotFoundError, ValueError, OSError):
            return [
                TextBlock(
                    f"[Media {block.uri} ({block.mime}) is no longer available in the media store]\n"
                )
            ]
        return [replace(block, uri=url)]
