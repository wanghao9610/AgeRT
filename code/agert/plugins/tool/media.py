"""Dedicated read-only tools for inspecting documents, images, and videos.

Defines ``ReadDocumentTool`` (``read_document``), ``ReadImageTool``
(``read_image``), and ``ReadVideoTool`` (``read_video``), registered under
``TOOLS``. All three accept either workspace paths (confined by
``session.resources["sandbox"]`` when configured) or ``media://`` store URIs,
and reject remote ``http(s)://`` URLs.
"""

from __future__ import annotations

import asyncio
import math
from pathlib import Path
import stat
from typing import TYPE_CHECKING, Any

from agert.core.message import MediaBlock, TextBlock
from agert.core.registry import TOOLS
from agert.plugins.media.ingest import get_policy, supports_native_video
from agert.plugins.media.schema import MediaRef
from agert.plugins.media.store import SCHEME, MediaStore, parse_media_uri, store_put
from agert.utils.media.documents import extract_document, render_pdf_pages
from agert.utils.media.images import crop_image, inspect_image, prepare_image_for_model
from agert.utils.media.mime import detect_mime
from agert.utils.media.videos import extract_video_frames, inspect_video
from agert.utils.network.urls import data_url, is_remote_url
from agert.utils.text.formatting import format_bytes

from .base import Tool
from .schema import ToolResult

if TYPE_CHECKING:
    from agert.core.message.base import Block
    from agert.core.session.base import Session
    from agert.plugins.media.base import Media


async def _read_source(
    session: Session, path: str
) -> tuple[bytes, str, str, MediaRef | None, Path | None]:
    """Load raw bytes and metadata from a workspace path or ``media://`` URI.

    Args:
        session: Active ``Session`` providing optional ``media``,
            ``media_policy``, and ``sandbox`` resources.
        path: Workspace file path (confined by sandbox when mounted) or
            ``media://<sha256>`` store URI.

    Returns:
        Five-tuple ``(data, mime, display_name, media_ref, local_blob_path)``.

    Raises:
        ValueError: On empty paths, remote URLs, malformed ``media://`` URIs,
            sandbox escapes, or files exceeding ``policy.max_attachment_bytes``.
        FileNotFoundError: If the target path or media blob does not exist.
    """
    if not isinstance(path, str) or not path.strip():
        raise ValueError("path must be a non-empty string")
    raw_path = path.strip()
    if is_remote_url(raw_path):
        raise ValueError(
            "remote URLs are not supported; pass a workspace path or media:// reference"
        )

    policy = get_policy(session)
    if raw_path.startswith(SCHEME):
        media_id = parse_media_uri(raw_path)
        if media_id is None:
            raise ValueError(f"invalid media URI: {raw_path!r}")
        store = session.resources.get("media")
        if store is None:
            raise ValueError("no media store is configured on this session")

        def _load_media() -> tuple[bytes, str, str, MediaRef, Path | None]:
            """Fetch blob bytes, metadata, and optional disk path off the event loop."""
            if isinstance(store, MediaStore):
                ref = store.stat(media_id)
                if ref.size > policy.max_attachment_bytes:
                    raise ValueError(
                        f"media {raw_path!r} ({format_bytes(ref.size)}) exceeds limit "
                        f"({format_bytes(policy.max_attachment_bytes)})"
                    )
                blob_path = store.path(media_id)
                data = store.get(media_id)
            else:
                data = store.get(media_id)
                if len(data) > policy.max_attachment_bytes:
                    raise ValueError(
                        f"media {raw_path!r} ({format_bytes(len(data))}) exceeds limit "
                        f"({format_bytes(policy.max_attachment_bytes)})"
                    )
                ref = MediaRef(media_id, raw_path, detect_mime(data), "", len(data))
                blob_path = None
            if not data:
                raise ValueError(f"media is empty: {raw_path}")
            mime = ref.mime or detect_mime(data, name=ref.name)
            return data, mime, ref.name or raw_path, ref, blob_path

        return await asyncio.to_thread(_load_media)

    def _stat_regular(file_path: Path) -> int:
        """Validate that ``file_path`` is a regular file and return its byte size."""
        st = file_path.stat()
        if stat.S_ISDIR(st.st_mode):
            raise IsADirectoryError(f"path is a directory: {raw_path}")
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(f"not a regular file: {raw_path}")
        return st.st_size

    sandbox = session.resources.get("sandbox")
    if sandbox is not None:
        # Pre-check file size on local sandboxes before reading; also enforce after
        # sandbox.read() for remote/container sandboxes that lack _resolve.
        if hasattr(sandbox, "_resolve"):
            resolved = sandbox._resolve(raw_path)
            size = await asyncio.to_thread(_stat_regular, resolved)
            if size > policy.max_attachment_bytes:
                raise ValueError(
                    f"file {raw_path!r} ({format_bytes(size)}) exceeds limit "
                    f"({format_bytes(policy.max_attachment_bytes)})"
                )
        data = await sandbox.read(raw_path)
        if len(data) > policy.max_attachment_bytes:
            raise ValueError(
                f"file {raw_path!r} ({format_bytes(len(data))}) exceeds limit "
                f"({format_bytes(policy.max_attachment_bytes)})"
            )
    else:
        target = Path(raw_path).expanduser()
        size = await asyncio.to_thread(_stat_regular, target)
        if size > policy.max_attachment_bytes:
            raise ValueError(
                f"file {raw_path!r} ({format_bytes(size)}) exceeds limit "
                f"({format_bytes(policy.max_attachment_bytes)})"
            )
        data = await asyncio.to_thread(target.read_bytes)

    if not data:
        raise ValueError(f"file is empty: {raw_path}")
    label = Path(raw_path).name or raw_path
    mime = await asyncio.to_thread(detect_mime, data, name=label)
    return data, mime, label, None, None


def _store_or_inline(
    store: Media | None, data: bytes, mime: str, *, name: str, meta: dict[str, Any]
) -> MediaBlock:
    """Create a ``MediaBlock`` backed by ``store`` when present, else an inline ``data:`` URL.

    Args:
        store: Session ``Media`` backend, or ``None`` when ``MediaPlugin`` is
            not mounted.
        data: Encoded media payload bytes.
        mime: MIME media type of ``data``.
        name: Display filename saved in sidecar metadata when stored.
        meta: Additional block metadata (dimensions, timestamps, captions).

    Returns:
        Store-referenced ``media://`` ``MediaBlock`` or inline ``data:``
        ``MediaBlock``.
    """
    if store is not None:
        ref = store_put(store, data, mime, name=name)
        return MediaBlock(ref.id, ref.uri, ref.mime, meta=meta)
    return MediaBlock("", data_url(data, mime), mime, meta=meta)


@TOOLS.register("read_document")
class ReadDocumentTool(Tool):
    """Inspect PDF, Office (``.docx``/``.pptx``/``.xlsx``), or plain-text documents.

    Supports reading an outline/table-of-contents, paginated text or spreadsheet
    sheets, and rendering PDF pages as images for charts or scanned documents.

    Attributes:
        name: Registered tool name ``"read_document"``.
        description: Model-facing tool description.
        parameters: JSON Schema accepting ``path``, ``mode``, ``start_page``,
            ``end_page``, ``sheet``, and ``dpi``.
        max_chars: Character cap per call when returning extracted text.
        max_render_pages: Maximum PDF pages rendered per ``mode="images"`` call.
        encoding: Fallback character encoding for plain-text documents.
    """

    name: str = "read_document"
    description: str = (
        "Read a PDF, Word (.docx), PowerPoint (.pptx), Excel (.xlsx), or text document "
        "from a workspace path or media:// URI. Use mode='outline' for structure/sheets, "
        "mode='text' for paginated text (1-based start_page..end_page), or mode='images' "
        "to render PDF pages visually for scans and charts."
    )
    parameters: dict[str, Any] = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Workspace file path or media://<id> reference.",
            },
            "mode": {
                "type": "string",
                "enum": ["text", "outline", "images"],
                "description": "Extraction mode: 'text' (default), 'outline', or 'images' (PDF only).",
            },
            "start_page": {
                "type": "integer",
                "minimum": 1,
                "description": "1-based starting page, slide, or section number.",
            },
            "end_page": {
                "type": "integer",
                "minimum": 1,
                "description": "1-based inclusive ending page, slide, or section number.",
            },
            "sheet": {
                "type": "string",
                "description": "Optional worksheet name when reading .xlsx workbooks.",
            },
            "dpi": {
                "type": "integer",
                "minimum": 72,
                "maximum": 300,
                "description": "Render DPI for PDF mode='images' (default 150).",
            },
        },
        "required": ["path"],
    }

    def __init__(
        self,
        max_chars: int = 24000,
        max_render_pages: int = 5,
        encoding: str = "utf-8",
    ) -> None:
        """Initialize the document tool with text/render caps and fallback encoding.

        Args:
            max_chars: Maximum extracted text characters returned per call.
            max_render_pages: Maximum PDF pages rendered per ``mode="images"``
                request.
            encoding: Fallback character encoding for plain-text documents.
        """
        self.max_chars: int = max_chars
        self.max_render_pages: int = max_render_pages
        self.encoding: str = encoding

    async def execute(self, args: dict[str, Any], session: Session) -> ToolResult:
        """Read document outline, paginated text, or rendered PDF page images.

        Args:
            args: Tool arguments containing required ``"path"`` and optional
                ``"mode"``, ``"start_page"``, ``"end_page"``, ``"sheet"``, and
                ``"dpi"``.
            session: Active ``Session`` providing optional media store, policy,
                and sandbox resources.

        Returns:
            ``ToolResult`` containing formatted text/outline or rendered page
            ``MediaBlock`` images.
        """
        mode = args.get("mode") or "text"
        if mode not in ("text", "outline", "images"):
            return ToolResult.of(f"invalid mode {mode!r}; expected 'text', 'outline', or 'images'", is_error=True)

        start = args.get("start_page")
        end = args.get("end_page")
        if start is not None and (isinstance(start, bool) or not isinstance(start, int) or start < 1):
            return ToolResult.of("start_page must be an integer >= 1", is_error=True)
        if end is not None and (isinstance(end, bool) or not isinstance(end, int) or end < 1):
            return ToolResult.of("end_page must be an integer >= 1", is_error=True)
        if start is not None and end is not None and end < start:
            return ToolResult.of("end_page must be >= start_page", is_error=True)

        data, mime, label, ref, _ = await _read_source(session, args["path"])
        policy = get_policy(session)
        store = session.resources.get("media")
        ref_str = ref.uri if ref is not None else args["path"]

        if mode == "images":
            if mime != "application/pdf" and not label.lower().endswith(".pdf"):
                return ToolResult.of(
                    "mode='images' is only supported for PDF files; use mode='text' or mode='outline'",
                    is_error=True,
                )
            raw_dpi = args.get("dpi")
            if raw_dpi is None:
                dpi = 150
            elif isinstance(raw_dpi, bool) or not isinstance(raw_dpi, int):
                return ToolResult.of("dpi must be an integer between 72 and 300", is_error=True)
            else:
                dpi = raw_dpi
            if dpi < 72 or dpi > 300:
                return ToolResult.of(f"dpi must be between 72 and 300, got {dpi}", is_error=True)
            p_start = start if start is not None else 1
            p_end = end if end is not None else p_start
            if p_end - p_start + 1 > self.max_render_pages:
                return ToolResult.of(
                    f"requested {p_end - p_start + 1} pages, which exceeds max_render_pages={self.max_render_pages}; "
                    f"narrow start_page..end_page",
                    is_error=True,
                )
            pages = list(range(p_start, p_end + 1))
            rendered = await asyncio.to_thread(
                render_pdf_pages, data, pages, dpi=dpi, max_edge=policy.max_image_edge
            )
            page_list = ", ".join(f"Page {p} ({w}x{h})" for p, _, _, (w, h) in rendered)
            blocks: list[Block] = [
                TextBlock(
                    f"Rendered {len(rendered)} PDF page(s) from {label} ({ref_str}) at {dpi} DPI:\n{page_list}\n"
                )
            ]
            for page_no, img_bytes, img_mime, (w, h) in rendered:
                ext = ".png" if img_mime == "image/png" else ".jpg"
                blocks.append(
                    await asyncio.to_thread(
                        _store_or_inline,
                        store,
                        img_bytes,
                        img_mime,
                        name=f"{label}-p{page_no}{ext}",
                        meta={
                            "width": w,
                            "height": h,
                            "page": page_no,
                            "caption": f"[Page {page_no} of {label}]",
                        },
                    )
                )
            return ToolResult(blocks)

        raw_sheet = args.get("sheet")
        if raw_sheet is not None and not isinstance(raw_sheet, str):
            return ToolResult.of("sheet must be a string", is_error=True)
        sheet = raw_sheet or None
        parsed = await asyncio.to_thread(
            extract_document, data, mime=mime, name=label, sheet=sheet, encoding=self.encoding
        )
        total = len(parsed.units)
        header = (
            f"Document: {label} ({parsed.format.upper()}, {total} unit(s), "
            f"{parsed.total_chars:,} chars, {format_bytes(len(data))}, ref: {ref_str})"
        )

        if mode == "outline":
            lines = [header]
            if parsed.outline:
                lines.append("Outline:\n" + "\n".join(parsed.outline))
            else:
                labels = [f"- {u.index}. {u.label} ({len(u.text):,} chars)" for u in parsed.units[:50]]
                if len(parsed.units) > 50:
                    labels.append(f"... (+{len(parsed.units) - 50} more)")
                lines.append("Units:\n" + ("\n".join(labels) if labels else "(empty)"))
            return ToolResult.of("\n\n".join(lines))

        if total == 0:
            return ToolResult.of(f"{header}\n\n(document has no extractable content)")

        p_start = int(start or 1)
        p_end = int(end if end is not None else total)
        if p_start > total:
            return ToolResult.of(
                f"start_page {p_start} exceeds document unit count ({total})", is_error=True
            )
        p_end = min(p_end, total)

        parts: list[str] = [f"{header}\nShowing units {p_start}..{p_end} of {total}:"]
        used = len(parts[0])
        truncated_at: int | None = None
        for unit in parsed.units[p_start - 1 : p_end]:
            body = unit.text or (
                "(no extractable text on this page; use mode='images' to inspect visually)"
                if parsed.format == "pdf"
                else "(empty)"
            )
            section = f"### {unit.label}\n{body}"
            # Stop before exceeding max_chars once at least one unit is included; if the
            # first unit alone exceeds max_chars, emit a truncated prefix with a resume hint.
            if used + len(section) + 2 > self.max_chars and len(parts) > 1:
                truncated_at = unit.index
                break
            if used + len(section) + 2 > self.max_chars:
                budget = max(1, self.max_chars - used - 20)
                remaining = min(len(section), budget)
                parts.append(section[:remaining] + "\n... [truncated]")
                truncated_at = unit.index + 1 if unit.index < p_end else None
                break
            parts.append(section)
            used += len(section) + 2

        if truncated_at is not None:
            parts.append(
                f"[Output capped at {self.max_chars:,} chars; request start_page={truncated_at} to continue]"
            )
        return ToolResult.of("\n\n".join(parts))


@TOOLS.register("read_image")
class ReadImageTool(Tool):
    """Read an image from workspace or ``media://`` with optional full-res cropping.

    Attributes:
        name: Registered tool name ``"read_image"``.
        description: Model-facing tool description.
        parameters: JSON Schema accepting ``path`` and optional ``crop``,
            ``unit``, and ``max_edge`` arguments.
    """

    name: str = "read_image"
    description: str = (
        "Inspect an image from a workspace path or media:// URI. Optionally pass "
        "crop=[x1, y1, x2, y2] to zoom in on a region cropped directly from the "
        "original full-resolution image (normalized 0..1 coordinates by default, or "
        "unit='pixels')."
    )
    parameters: dict[str, Any] = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Workspace image path or media://<id> reference.",
            },
            "crop": {
                "type": "array",
                "items": {"type": "number"},
                "minItems": 4,
                "maxItems": 4,
                "description": "Optional crop box [x1, y1, x2, y2].",
            },
            "unit": {
                "type": "string",
                "enum": ["normalized", "pixels"],
                "description": "Coordinate unit for crop: 'normalized' (0..1, default) or 'pixels'.",
            },
            "max_edge": {
                "type": "integer",
                "minimum": 64,
                "maximum": 4096,
                "description": "Optional longest-side pixel cap for the returned image.",
            },
        },
        "required": ["path"],
    }

    async def execute(self, args: dict[str, Any], session: Session) -> ToolResult:
        """Load an image or lossless crop from the full-resolution source.

        Args:
            args: Tool arguments containing required ``"path"`` and optional
                ``"crop"``, ``"unit"``, and ``"max_edge"``.
            session: Active ``Session`` providing optional media store, policy,
                and sandbox resources.

        Returns:
            ``ToolResult`` pairing a metadata summary ``TextBlock`` with the
            resulting ``MediaBlock``.
        """
        data, mime, label, ref, _ = await _read_source(session, args["path"])
        if not mime.startswith("image/") or mime == "image/svg+xml":
            return ToolResult.of(
                f"{label!r} has type {mime!r}, not a supported raster image",
                is_error=True,
            )

        policy = get_policy(session)
        store = session.resources.get("media")
        raw_edge = args.get("max_edge")
        if raw_edge is None:
            max_edge = policy.max_image_edge
        elif isinstance(raw_edge, bool) or not isinstance(raw_edge, int):
            return ToolResult.of("max_edge must be an integer between 64 and 4096", is_error=True)
        else:
            max_edge = raw_edge
        if max_edge < 64 or max_edge > 4096:
            return ToolResult.of("max_edge must be between 64 and 4096", is_error=True)

        info = await asyncio.to_thread(inspect_image, data, mime)
        crop = args.get("crop")

        if crop is not None:
            if not isinstance(crop, (list, tuple)):
                return ToolResult.of("crop must be a 4-element [x1, y1, x2, y2] list", is_error=True)
            unit = args.get("unit") or "normalized"
            out_bytes, out_mime, px_box, (out_w, out_h) = await asyncio.to_thread(
                crop_image, data, crop, unit=unit, max_edge=max_edge
            )
            source_ref = ref.uri if ref is not None else args["path"]
            meta = {
                "name": f"{label} (crop)",
                "width": out_w,
                "height": out_h,
                "crop": list(px_box),
                "caption": f"[Cropped {label} px={px_box} -> {out_w}x{out_h}]",
            }
            block = await asyncio.to_thread(
                _store_or_inline, store, out_bytes, out_mime, name=f"crop-{label}", meta=meta
            )
            summary = (
                f"Cropped image {label} ({info.width}x{info.height} original, ref: {source_ref}) "
                f"at pixels {px_box} -> {out_w}x{out_h}.\n"
            )
            return ToolResult((TextBlock(summary), block))

        # Store workspace originals in MediaStore so subsequent crops stay lossless
        # and session history remains compact; MediaHook resizes on send.
        if store is not None:
            stored = ref or await asyncio.to_thread(store_put, store, data, mime, name=label)
            meta = {
                "name": label,
                "width": info.width,
                "height": info.height,
                "size": len(data),
                "max_edge": max_edge,
                "caption": f"[Image: {label} ({info.width}x{info.height})]",
            }
            block = MediaBlock(stored.id, stored.uri, stored.mime, meta=meta)
            summary = (
                f"Image: {label} ({info.width}x{info.height}, {info.format}, "
                f"{format_bytes(len(data))}, ref: {stored.uri})\n"
            )
            return ToolResult((TextBlock(summary), block))

        out_bytes, out_mime, (out_w, out_h) = await asyncio.to_thread(
            prepare_image_for_model, data, mime, max_edge=max_edge
        )
        meta = {
            "name": label,
            "width": out_w,
            "height": out_h,
            "size": len(data),
            "caption": f"[Image: {label} ({info.width}x{info.height})]",
        }
        block = MediaBlock("", data_url(out_bytes, out_mime), out_mime, meta=meta)
        summary = f"Image: {label} ({info.width}x{info.height}, {info.format}, {format_bytes(len(data))})\n"
        return ToolResult((TextBlock(summary), block))


@TOOLS.register("read_video")
class ReadVideoTool(Tool):
    """Inspect video metadata, send native video when supported, or sample timestamped frames.

    Attributes:
        name: Registered tool name ``"read_video"``.
        description: Model-facing tool description.
        parameters: JSON Schema accepting ``path``, ``mode``, ``start``,
            ``end``, ``num_frames``, and ``fps``.
        max_frames: Hard upper bound on frames returned in a single call.
    """

    name: str = "read_video"
    description: str = (
        "Inspect a video from a workspace path or media:// URI. Supports mode='info' "
        "(metadata only), mode='frames' (sample timestamped frames across optional "
        "start..end seconds), mode='native' (native video_url when supported by the "
        "model and within size limit, else falls back to frames), and mode='auto' (default)."
    )
    parameters: dict[str, Any] = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Workspace video path or media://<id> reference.",
            },
            "mode": {
                "type": "string",
                "enum": ["auto", "frames", "native", "info"],
                "description": "Inspection mode: 'auto' (default), 'frames', 'native', or 'info'.",
            },
            "start": {
                "type": "number",
                "minimum": 0,
                "description": "Optional start time in seconds for frame extraction.",
            },
            "end": {
                "type": "number",
                "minimum": 0,
                "description": "Optional end time in seconds for frame extraction.",
            },
            "num_frames": {
                "type": "integer",
                "minimum": 1,
                "maximum": 24,
                "description": "Number of evenly spaced frames to extract.",
            },
            "fps": {
                "type": "number",
                "minimum": 0.05,
                "maximum": 5.0,
                "description": "Optional frame rate for extraction (capped at max_frames).",
            },
        },
        "required": ["path"],
    }

    def __init__(self, max_frames: int = 24) -> None:
        """Initialize the video tool with its per-call frame cap.

        Args:
            max_frames: Maximum number of sampled frames returned per call.
        """
        self.max_frames: int = max_frames

    async def execute(self, args: dict[str, Any], session: Session) -> ToolResult:
        """Inspect video metadata, attach native video, or extract sampled frames.

        Args:
            args: Tool arguments containing required ``"path"`` and optional
                ``"mode"``, ``"start"``, ``"end"``, ``"num_frames"``, and
                ``"fps"``.
            session: Active ``Session`` providing model capabilities, optional
                media store, policy, and sandbox resources.

        Returns:
            ``ToolResult`` containing metadata text, a native video
            ``MediaBlock``, or timestamped JPEG frame ``MediaBlock``s.
        """
        mode = args.get("mode") or "auto"
        if mode not in ("auto", "frames", "native", "info"):
            return ToolResult.of(
                f"invalid mode {mode!r}; expected 'auto', 'frames', 'native', or 'info'",
                is_error=True,
            )

        data, mime, label, ref, blob_path = await _read_source(session, args["path"])
        if not mime.startswith("video/"):
            return ToolResult.of(
                f"{label!r} has type {mime!r}, not a supported video file",
                is_error=True,
            )

        policy = get_policy(session)
        store = session.resources.get("media")
        # Persist workspace videos into MediaStore up front so decoders can seek
        # on disk directly and subsequent tool calls can reuse the media:// URI.
        if ref is None and store is not None:

            def _persist_video() -> tuple[MediaRef, Path | None]:
                """Store raw video bytes and return its ref and on-disk blob path."""
                stored = store_put(store, data, mime, name=label)
                path_obj = store.path(stored.id) if isinstance(store, MediaStore) else None
                return stored, path_obj

            ref, blob_path = await asyncio.to_thread(_persist_video)

        source: Path | bytes = blob_path if blob_path is not None else data
        location = ref.uri if ref is not None else args["path"]
        native = supports_native_video(session.model)
        fits = len(data) <= policy.max_video_bytes

        start = args.get("start")
        end = args.get("end")
        fps = args.get("fps")
        raw_frames = args.get("num_frames")
        if start is not None and (
            isinstance(start, bool)
            or not isinstance(start, (int, float))
            or not math.isfinite(start)
            or start < 0
        ):
            return ToolResult.of("start must be a finite number >= 0", is_error=True)
        if end is not None and (
            isinstance(end, bool)
            or not isinstance(end, (int, float))
            or not math.isfinite(end)
            or end < 0
        ):
            return ToolResult.of("end must be a finite number >= 0", is_error=True)
        if start is not None and end is not None and end < start:
            return ToolResult.of("end must be >= start", is_error=True)
        if fps is not None and (
            isinstance(fps, bool)
            or not isinstance(fps, (int, float))
            or not math.isfinite(fps)
            or fps <= 0
        ):
            return ToolResult.of("fps must be a finite positive number", is_error=True)
        if raw_frames is None:
            num_frames = policy.video_frames
        elif isinstance(raw_frames, bool) or not isinstance(raw_frames, int) or raw_frames < 1:
            return ToolResult.of("num_frames must be an integer >= 1", is_error=True)
        else:
            num_frames = raw_frames
        ranged = start is not None or end is not None or fps is not None

        if mode == "info":
            meta = await asyncio.to_thread(inspect_video, source)
            dur = f"{meta.duration:.2f}s" if meta.duration > 0 else "unknown"
            rate = f"{meta.fps:.2f}" if meta.fps > 0 else "unknown"
            text = (
                f"Video: {label} (ref: {location})\n"
                f"- Duration: {dur}\n"
                f"- Resolution: {meta.width}x{meta.height}\n"
                f"- FPS: {rate} (frames: {meta.frame_count or 'unknown'})\n"
                f"- Codec: {meta.codec or 'unknown'}\n"
                f"- Audio track: {'yes' if meta.has_audio else 'no'}\n"
                f"- Size: {format_bytes(len(data))}\n"
                f"- Native video_url eligible on current model: "
                f"{'yes' if (native and fits) else 'no'}"
            )
            return ToolResult.of(text)

        # Decide between native video_url and client-side frame extraction.
        # Allow native passthrough without metadata only when optional decoding
        # libraries are absent (RuntimeError), never when the video is corrupt (ValueError).
        meta = None
        try:
            meta = await asyncio.to_thread(inspect_video, source)
        except RuntimeError:
            meta = None
        except ValueError as error:
            return ToolResult.of(f"failed to inspect video {label!r}: {error}", is_error=True)

        use_native = False
        note = ""
        if mode in ("auto", "native") and not ranged:
            dur_val = meta.duration if meta is not None else 0.0
            if not native:
                note = "current model does not accept native video_url"
            elif not fits:
                note = (
                    f"video size {format_bytes(len(data))} exceeds limit "
                    f"{format_bytes(policy.max_video_bytes)}"
                )
            elif mode == "auto" and dur_val > policy.inline_video_seconds:
                note = (
                    f"duration {dur_val:.1f}s exceeds direct native threshold "
                    f"{policy.inline_video_seconds:.0f}s"
                )
            else:
                use_native = True
        elif mode == "native" and ranged:
            note = "time-range or fps sampling uses extracted frames"

        if use_native:
            dur_val = meta.duration if meta is not None else 0.0
            dims = f"{meta.width}x{meta.height}" if (meta and meta.width and meta.height) else "unknown"
            info = {
                "name": label,
                "duration": dur_val,
                "width": meta.width if meta else 0,
                "height": meta.height if meta else 0,
                "size": len(data),
                "caption": f"[Video: {label} ({dur_val:.1f}s, {dims})]",
            }
            if ref is not None:
                block = MediaBlock(ref.id, ref.uri, ref.mime, meta=info)
            else:
                block = MediaBlock("", data_url(data, mime), mime, meta=info)
            summary = (
                f"Attached native video {label} ({dur_val:.1f}s, {dims}, "
                f"{format_bytes(len(data))}, ref: {location}).\n"
            )
            return ToolResult((TextBlock(summary), block))

        meta, frames = await asyncio.to_thread(
            extract_video_frames,
            source,
            start=float(start or 0.0),
            end=float(end) if end is not None else None,
            num_frames=num_frames,
            fps=float(fps) if fps is not None else None,
            max_frames=self.max_frames,
            max_edge=policy.max_frame_edge,
        )
        dur = f"{meta.duration:.2f}s" if meta.duration > 0 else "unknown duration"
        span = f"{float(start or 0.0):.2f}s..{(float(end) if end is not None else meta.duration):.2f}s"
        reason = f" ({note})" if note else ""
        stamps = ", ".join(f"#{i} {f.timestamp:.2f}s" for i, f in enumerate(frames, start=1))
        blocks = [
            TextBlock(
                f"Extracted {len(frames)} frame(s) from {label} ({dur}, "
                f"{meta.width}x{meta.height}, ref: {location}) over {span}{reason}:\n"
                f"Frames in order: {stamps}\n"
            )
        ]
        for idx, frame in enumerate(frames, start=1):
            blocks.append(
                await asyncio.to_thread(
                    _store_or_inline,
                    store,
                    frame.data,
                    frame.mime,
                    name=f"{label}-frame-{idx}.jpg",
                    meta={
                        "timestamp": frame.timestamp,
                        "width": frame.width,
                        "height": frame.height,
                        "source_video": location,
                        "caption": f"[Video frame {idx}/{len(frames)} at {frame.timestamp:.2f}s]",
                    },
                )
            )
        return ToolResult(blocks)
