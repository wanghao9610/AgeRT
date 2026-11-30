"""Unified attachment ingestion and staged direct-injection pipeline.

Shared across CLI ``@file`` mentions, Web UI uploads/mentions, SDK
``attachments``, and MCP server ``attachments``. Stores original binary assets
in ``session.resources["media"]`` (when available) so tools can re-inspect them
at full resolution or across arbitrary pages/time ranges, while injecting a
budget-conscious staged representation into the user message.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
import stat
from typing import TYPE_CHECKING, Any

from agert.core.message import Block, MediaBlock, Message, TextBlock
from agert.utils.files.paths import (
    TRAILING_PUNCT,
    extract_at_mentions,
    resolve_workspace_path,
)
from agert.utils.media.documents import extract_document, render_pdf_pages
from agert.utils.media.images import inspect_image, prepare_image_for_model
from agert.utils.media.mime import classify_media, detect_mime, is_rich_attachment
from agert.utils.media.videos import extract_video_frames, inspect_video
from agert.utils.network.urls import data_url, is_remote_url
from agert.utils.text.formatting import format_bytes

from .schema import Attachment, IngestedAttachment, MediaPolicy, MediaRef
from .store import SCHEME, MediaStore, parse_media_uri, store_put

if TYPE_CHECKING:
    from collections.abc import Sequence

    from agert.core.session.base import Session

    from .base import Media

# Accepted attachment payload shapes for SDK, CLI, Web, and MCP entry points.
AttachmentInput = (
    str
    | os.PathLike[str]
    | MediaBlock
    | Attachment
    | tuple[bytes, str]
    | tuple[bytes, str, str]
)


def supports_native_video(model: Any) -> bool:
    """Return ``True`` if ``model`` declares native ``video_url`` support.

    Args:
        model: Model backend instance inspected for its ``media_kinds`` attribute.

    Returns:
        ``True`` when ``"video"`` is listed in ``model.media_kinds``.
    """
    return "video" in getattr(model, "media_kinds", ())


def get_policy(session: Session) -> MediaPolicy:
    """Return the active ``MediaPolicy`` for ``session``, or defaults.

    Args:
        session: Active ``Session`` whose ``resources`` may contain
            ``"media_policy"``.

    Returns:
        Configured ``MediaPolicy``, or a default ``MediaPolicy()`` instance.
    """
    policy = session.resources.get("media_policy")
    return policy if isinstance(policy, MediaPolicy) else MediaPolicy()


def _coerce_attachment(item: AttachmentInput) -> tuple[str, Any]:
    """Classify an ``AttachmentInput`` into ``(kind_tag, payload)``.

    Args:
        item: Caller-supplied attachment input (path, ``MediaBlock``,
            ``Attachment``, or ``(bytes, mime[, name])`` tuple).

    Returns:
        Two-tuple ``(tag, payload)`` where ``tag`` is ``"block"``, ``"bytes"``,
        or ``"path"``.

    Raises:
        TypeError: If ``item`` does not match any supported attachment shape.
    """
    if isinstance(item, MediaBlock):
        return "block", item
    if isinstance(item, Attachment):
        return "bytes", (item.data, item.mime, item.name)
    if isinstance(item, tuple):
        if len(item) == 2 and isinstance(item[0], (bytes, bytearray)) and isinstance(item[1], str):
            return "bytes", (bytes(item[0]), item[1], "")
        if (
            len(item) == 3
            and isinstance(item[0], (bytes, bytearray))
            and isinstance(item[1], str)
            and isinstance(item[2], str)
        ):
            return "bytes", (bytes(item[0]), item[1], item[2])
        raise TypeError(
            "tuple attachment must be (bytes, mime) or (bytes, mime, name)"
        )
    if isinstance(item, (str, os.PathLike)):
        return "path", os.fspath(item)
    raise TypeError(
        f"unsupported attachment type {type(item).__name__}; expected path, MediaBlock, Attachment, or (bytes, mime)"
    )


def _attachment_text(text: str, label: str) -> TextBlock:
    """Create a synthetic attachment ``TextBlock`` tagged so ``RewindCommand`` skips it.

    Args:
        text: Synthetic header, excerpt, or frame-caption text injected for the
            model.
        label: Human-readable attachment label recorded in ``meta["attachment"]``.

    Returns:
        ``TextBlock`` carrying ``meta={"attachment": label}``.
    """
    return TextBlock(text, meta={"attachment": label})


def _load_stored_media(
    store: Media, media_id: str, uri: str, fallback_mime: str, max_bytes: int
) -> tuple[MediaRef, bytes]:
    """Load metadata and raw bytes from ``store`` (invoked in a worker thread).

    Args:
        store: Session ``Media`` backend holding the asset.
        media_id: Validated 64-hex-digit content identifier.
        uri: Original ``media://`` URI string used in fallback metadata and errors.
        fallback_mime: MIME type fallback when ``store`` is not a ``MediaStore``.
        max_bytes: Maximum byte size permitted before loading into memory.

    Returns:
        Two-tuple ``(MediaRef, raw_bytes)``.

    Raises:
        ValueError: If the stored asset's size exceeds ``max_bytes``.
        FileNotFoundError: If ``media_id`` is missing from ``store``.
    """
    if isinstance(store, MediaStore):
        ref = store.stat(media_id)
        if ref.size > max_bytes:
            label = ref.name or uri
            raise ValueError(
                f"attachment {label!r} ({format_bytes(ref.size)}) exceeds limit "
                f"({format_bytes(max_bytes)})"
            )
        return ref, store.get(media_id)
    data = store.get(media_id)
    if len(data) > max_bytes:
        raise ValueError(
            f"attachment {uri!r} ({format_bytes(len(data))}) exceeds limit "
            f"({format_bytes(max_bytes)})"
        )
    return MediaRef(media_id, uri, fallback_mime, size=len(data)), data


def _stat_regular_file(path: Path) -> int:
    """Validate that ``path`` is a regular file and return its byte size."""
    st = path.stat()
    if stat.S_ISDIR(st.st_mode):
        raise IsADirectoryError(f"path is a directory: {path}")
    if not stat.S_ISREG(st.st_mode):
        raise ValueError(f"not a regular file: {path}")
    return st.st_size


def _stage_image(
    data: bytes,
    mime: str,
    label: str,
    store: Media | None,
    policy: MediaPolicy,
) -> IngestedAttachment:
    """Store an original image and build its staged text + ``MediaBlock`` pair.

    Args:
        data: Raw image bytes.
        mime: Detected MIME type for the image.
        label: Display filename for headers and UI chips.
        store: Session ``Media`` store, or ``None`` to inline a resized data URL.
        policy: Active ``MediaPolicy`` providing ``max_image_edge``.

    Returns:
        ``IngestedAttachment`` with descriptive header and ``MediaBlock``.
    """
    info = inspect_image(data, mime=mime)
    dims_str = f"{info.width}x{info.height}" if info.width and info.height else "unknown size"
    size_str = format_bytes(len(data))
    if store is not None:
        # Persist the full-resolution original; MediaHook downscales on outgoing requests.
        ref = store_put(store, data, mime, name=label)
        block = MediaBlock(
            ref.id,
            ref.uri,
            ref.mime,
            meta={"name": label, "width": info.width, "height": info.height, "size": len(data)},
        )
        header = (
            f"[Attached image: {label} ({dims_str}, {size_str}, ref: {ref.uri}) "
            f"— use read_image with crop to zoom in on fine details]\n"
        )
        return IngestedAttachment(
            blocks=(_attachment_text(header, label), block),
            ref=ref,
            label=label,
            kind="image",
            summary=f"{dims_str}, {size_str}",
        )

    # Without a media store, downscale immediately and embed as a data: URL.
    out_bytes, out_mime, (w, h) = prepare_image_for_model(
        data, mime, max_edge=policy.max_image_edge
    )
    block = MediaBlock(
        "",
        data_url(out_bytes, out_mime),
        out_mime,
        meta={"name": label, "width": w, "height": h, "size": len(data)},
    )
    header = f"[Attached image: {label} ({dims_str}, {size_str})]\n"
    return IngestedAttachment(
        blocks=(_attachment_text(header, label), block),
        ref=None,
        label=label,
        kind="image",
        summary=f"{dims_str}, {size_str}",
    )


def _stage_document(
    data: bytes,
    mime: str,
    label: str,
    store: Media | None,
    policy: MediaPolicy,
    ref_hint: str,
) -> IngestedAttachment:
    """Store an original document and expand small docs or stage outline + preview for large ones.

    Scanned PDFs with virtually no extractable text automatically render their
    opening pages as images when ``pypdfium2`` and ``Pillow`` are available.

    Args:
        data: Raw document bytes.
        mime: Detected document MIME type.
        label: Display filename for headers and UI chips.
        store: Optional session ``Media`` store backing ``media://`` lookups.
        policy: Active ``MediaPolicy`` controlling inline page/char thresholds.
        ref_hint: Fallback path or URI string referenced in ``read_document``
            instructions when ``store`` is ``None``.

    Returns:
        ``IngestedAttachment`` with staged text and optional rendered-page
        ``MediaBlock`` previews.
    """
    ref = store_put(store, data, mime, name=label) if store is not None else None
    target_ref = ref.uri if ref is not None else ref_hint
    size_str = format_bytes(len(data))

    try:
        parsed = extract_document(data, mime=mime, name=label)
    except RuntimeError as error:
        # Missing optional dependency: preserve ref and surface clear install instructions.
        note = f"[Attached document: {label} ({size_str}, ref: {target_ref}) — {error}]\n"
        return IngestedAttachment(
            blocks=(_attachment_text(note, label),),
            ref=ref,
            label=label,
            kind="document",
            summary=f"{size_str} (parser unavailable)",
        )

    unit_count = len(parsed.units)
    unit_word = {"pdf": "page", "pptx": "slide", "xlsx": "section", "docx": "section"}.get(
        parsed.format, "unit"
    )
    plural = f"{unit_count} {unit_word}{'s' * (unit_count != 1)}"

    # Detect scanned/image-only PDFs that contain virtually no extractable text.
    if (
        parsed.format == "pdf"
        and unit_count > 0
        and all(len(u.text.strip()) < 10 for u in parsed.units)
    ):
        blocks: list[Block] = []
        preview_pages = list(range(1, min(unit_count, 2) + 1))
        try:
            rendered = render_pdf_pages(
                data, preview_pages, dpi=150, max_edge=policy.max_image_edge
            )
            extra_text = "\n".join(
                f"### {u.label}\n{u.text}" for u in parsed.units if u.text.strip()
            )
            note = (
                f"[Attached PDF: {label} ({plural}, {size_str}, ref: {target_ref}). "
                f"Little or no extractable text detected (likely scanned/image-heavy). "
                f"Rendered page(s) {', '.join(map(str, preview_pages))} below; "
                f"use read_document(path='{target_ref}', mode='images', start_page=..., end_page=...) "
                f"for additional pages.]\n"
            )
            if extra_text:
                note += f"\n{extra_text}\n"
            blocks.append(_attachment_text(note, label))
            for page_no, img_bytes, img_mime, (w, h) in rendered:
                blocks.append(_attachment_text(f"[Page {page_no} of {label}]", label))
                if store is not None:
                    ext = ".png" if img_mime == "image/png" else ".jpg"
                    img_ref = store_put(store, img_bytes, img_mime, name=f"{label}-p{page_no}{ext}")
                    blocks.append(
                        MediaBlock(
                            img_ref.id,
                            img_ref.uri,
                            img_ref.mime,
                            meta={"width": w, "height": h, "page": page_no, "source_doc": target_ref},
                        )
                    )
                else:
                    blocks.append(
                        MediaBlock(
                            "",
                            data_url(img_bytes, img_mime),
                            img_mime,
                            meta={"width": w, "height": h, "page": page_no},
                        )
                    )
            return IngestedAttachment(
                blocks=tuple(blocks),
                ref=ref,
                label=label,
                kind="document",
                summary=f"{plural}, rendered {len(rendered)} page(s)",
            )
        except (RuntimeError, ValueError):
            # Fall back to standard text/outline staging if PDF rendering is unavailable.
            pass

    small = (
        unit_count <= policy.inline_doc_pages
        and parsed.total_chars <= policy.inline_doc_chars
    )
    if small:
        sections = [f"### {u.label}\n{u.text or '(no text)'}" for u in parsed.units]
        body = "\n\n".join(sections) if sections else "(empty document)"
        header = (
            f"[Attached document: {label} ({parsed.format.upper()}, {plural}, {size_str}, "
            f"ref: {target_ref})]\n\n{body}\n"
        )
        return IngestedAttachment(
            blocks=(_attachment_text(header, label),),
            ref=ref,
            label=label,
            kind="document",
            summary=f"{plural}, full text",
        )

    # Large document: inject metadata, outline/TOC, and opening excerpt only.
    parts = [
        f"[Attached document: {label} ({parsed.format.upper()}, {plural}, "
        f"{parsed.total_chars:,} chars, {size_str}, ref: {target_ref})]"
    ]
    if parsed.outline:
        shown_outline = parsed.outline[:30]
        extra = len(parsed.outline) - len(shown_outline)
        outline_text = "\n".join(shown_outline)
        if extra > 0:
            outline_text += f"\n... (+{extra} more outline entries)"
        parts.append(f"Outline / Contents:\n{outline_text}")
    if parsed.units:
        first = parsed.units[0]
        excerpt = first.text[:2500]
        if len(first.text) > 2500:
            excerpt += "\n... [truncated]"
        parts.append(f"Preview ({first.label}):\n{excerpt or '(no extractable text)'}")
    hint = (
        f"Use read_document(path='{target_ref}', mode='text', start_page=..., end_page=...) "
        f"to read specific ranges"
    )
    if parsed.format == "pdf":
        hint += " (or mode='images' for charts/scans)"
    elif parsed.format == "xlsx":
        hint += " (with optional sheet='...')"
    parts.append(hint + ".")
    return IngestedAttachment(
        blocks=(_attachment_text("\n\n".join(parts) + "\n", label),),
        ref=ref,
        label=label,
        kind="document",
        summary=f"{plural}, outline & preview",
    )


def _stage_video(
    data: bytes,
    mime: str,
    label: str,
    store: Media | None,
    policy: MediaPolicy,
    native: bool,
    ref_hint: str,
) -> IngestedAttachment:
    """Store an original video and deliver either native video or overview frames.

    Args:
        data: Raw video container bytes.
        mime: Detected video MIME type.
        label: Display filename for headers and UI chips.
        store: Optional session ``Media`` store backing ``media://`` lookups.
        policy: Active ``MediaPolicy`` governing duration/byte limits and frame
            sampling density.
        native: Whether the session's model declares native ``video_url`` support.
        ref_hint: Fallback path or URI string referenced in ``read_video`` hints
            when ``store`` is ``None``.

    Returns:
        ``IngestedAttachment`` carrying a native video ``MediaBlock``, sampled
        overview JPEG frames, or a diagnostic text notice on decode failure.
    """
    ref = store_put(store, data, mime, name=label) if store is not None else None
    target = ref.uri if ref is not None else ref_hint
    size = format_bytes(len(data))
    source: Path | bytes = store.path(ref.id) if (isinstance(store, MediaStore) and ref is not None) else data

    # Distinguish missing decoding libraries (RuntimeError: native passthrough may still
    # work) from corrupt containers (ValueError: fail early with a clear notice).
    meta = None
    probe_err: str | None = None
    corrupt = False
    try:
        meta = inspect_video(source)
    except RuntimeError as error:
        probe_err = str(error)
    except ValueError as error:
        probe_err = str(error)
        corrupt = True

    if corrupt:
        note = (
            f"[Attached video: {label} ({size}, ref: {target}) — "
            f"failed to decode video: {probe_err}]\n"
        )
        return IngestedAttachment(
            blocks=(_attachment_text(note, label),),
            ref=ref,
            label=label,
            kind="video",
            summary=f"{size} (unreadable video)",
        )

    duration = meta.duration if meta is not None else 0.0
    dims = f"{meta.width}x{meta.height}" if (meta is not None and meta.width and meta.height) else "unknown resolution"
    dur = f"{duration:.1f}s" if duration > 0 else "unknown duration"

    inline = (
        native
        and len(data) <= policy.max_video_bytes
        and (duration == 0.0 or duration <= policy.inline_video_seconds)
    )
    if inline:
        info = {
            "name": label,
            "duration": duration,
            "width": meta.width if meta else 0,
            "height": meta.height if meta else 0,
            "size": len(data),
        }
        if ref is not None:
            block = MediaBlock(ref.id, ref.uri, ref.mime, meta=info)
        else:
            block = MediaBlock("", data_url(data, mime), mime, meta=info)
        header = (
            f"[Attached video: {label} ({dur}, {dims}, {size}, ref: {target}) "
            f"— use read_video(path='{target}', start=..., end=...) to inspect specific moments]\n"
        )
        return IngestedAttachment(
            blocks=(_attachment_text(header, label), block),
            ref=ref,
            label=label,
            kind="video",
            summary=f"{dur}, {dims}, native",
        )

    # Long video, oversized video, or non-native-video backend -> extract overview frames.
    try:
        meta, frames = extract_video_frames(
            source,
            num_frames=policy.video_frames,
            max_frames=max(policy.video_frames, 12),
            max_edge=policy.max_frame_edge,
        )
    except (RuntimeError, ValueError) as error:
        detail = probe_err or str(error)
        note = (
            f"[Attached video: {label} ({size}, ref: {target}) — "
            f"cannot send video natively to this model and frame extraction failed: {detail}]\n"
        )
        return IngestedAttachment(
            blocks=(_attachment_text(note, label),),
            ref=ref,
            label=label,
            kind="video",
            summary=f"{size} (extraction failed)",
        )

    dur = f"{meta.duration:.1f}s" if meta.duration > 0 else "unknown duration"
    dims = f"{meta.width}x{meta.height}" if meta.width and meta.height else "unknown resolution"
    fps = f", {meta.fps:.1f}fps" if meta.fps > 0 else ""
    blocks: list[Block] = [
        _attachment_text(
            f"[Attached video: {label} ({dur}, {dims}{fps}, {size}, ref: {target}). "
            f"Showing {len(frames)} overview frames; call "
            f"read_video(path='{target}', start=..., end=...) for closer inspection.]\n",
            label,
        )
    ]
    for idx, frame in enumerate(frames, start=1):
        blocks.append(
            _attachment_text(
                f"[Video frame {idx}/{len(frames)} at {frame.timestamp:.2f}s]", label
            )
        )
        fmeta = {
            "timestamp": frame.timestamp,
            "width": frame.width,
            "height": frame.height,
            "source_video": target,
        }
        if store is not None:
            fref = store_put(store, frame.data, frame.mime, name=f"{label}-frame-{idx}.jpg")
            blocks.append(MediaBlock(fref.id, fref.uri, fref.mime, meta=fmeta))
        else:
            blocks.append(MediaBlock("", data_url(frame.data, frame.mime), frame.mime, meta=fmeta))

    return IngestedAttachment(
        blocks=tuple(blocks),
        ref=ref,
        label=label,
        kind="video",
        summary=f"{dur}, {len(frames)} frames",
    )


def _stage_payload(
    data: bytes,
    mime: str,
    label: str,
    session: Session,
    ref_hint: str,
) -> IngestedAttachment:
    """Run synchronous CPU-bound media/document staging for raw bytes.

    Args:
        data: Raw non-empty attachment payload bytes.
        mime: Optional MIME type hint refined by magic-byte detection.
        label: Display filename for headers and store metadata.
        session: Active ``Session`` supplying ``model``, ``media`` store, and
            ``media_policy``.
        ref_hint: Fallback reference path or URI used when no media store is
            mounted.

    Returns:
        Modality-appropriate ``IngestedAttachment``.

    Raises:
        ValueError: If ``data`` is empty or exceeds ``policy.max_attachment_bytes``.
    """
    policy = get_policy(session)
    if not data:
        raise ValueError(f"attachment {label!r} is empty")
    if len(data) > policy.max_attachment_bytes:
        raise ValueError(
            f"attachment {label!r} ({format_bytes(len(data))}) exceeds limit "
            f"({format_bytes(policy.max_attachment_bytes)})"
        )
    detected = detect_mime(data, name=label, hint=mime)
    kind = classify_media(detected, label)
    store = session.resources.get("media")

    if kind == "image":
        return _stage_image(data, detected, label, store, policy)
    if kind == "document":
        return _stage_document(data, detected, label, store, policy, ref_hint)
    if kind == "video":
        return _stage_video(
            data,
            detected,
            label,
            store,
            policy,
            supports_native_video(session.model),
            ref_hint,
        )
    if kind == "audio":
        if store is not None:
            ref = store_put(store, data, detected, name=label)
            block = MediaBlock(ref.id, ref.uri, ref.mime, meta={"name": label, "size": len(data)})
        else:
            ref = None
            block = MediaBlock("", data_url(data, detected), detected, meta={"name": label})
        return IngestedAttachment(
            blocks=(
                _attachment_text(f"[Attached audio: {label} ({format_bytes(len(data))})]\n", label),
                block,
            ),
            ref=ref,
            label=label,
            kind="audio",
            summary=format_bytes(len(data)),
        )

    # Plain text / code explicitly passed via SDK attachments.
    text = data.decode("utf-8", errors="replace")
    clipped = len(text) > policy.inline_doc_chars
    body = text[: policy.inline_doc_chars] + ("\n... [truncated; use read_file for full content]" if clipped else "")
    header = f"[Attached file: {label} ({format_bytes(len(data))})]\n\n{body}\n"
    return IngestedAttachment(
        blocks=(_attachment_text(header, label),),
        ref=None,
        label=label,
        kind="text",
        summary=format_bytes(len(data)),
    )


async def ingest_attachment(
    item: AttachmentInput,
    session: Session,
    *,
    sandbox_check: bool = False,
) -> IngestedAttachment:
    """Ingest one attachment into staged ``Block``s for ``session``.

    Args:
        item: Local path, ``media://`` URI, ``MediaBlock``, ``Attachment``, or
            ``(bytes, mime[, name])`` tuple.
        session: Active ``Session`` providing ``model``, optional ``media``
            store, ``media_policy``, and optional ``sandbox``.
        sandbox_check: When ``True`` and ``session.resources["sandbox"]`` is
            present, read filesystem paths through the sandbox so callers cannot
            escape workspace confinement.

    Returns:
        ``IngestedAttachment`` with staged blocks and display summary.

    Raises:
        TypeError: If ``item`` has an unsupported attachment type.
        ValueError: If a remote URL is passed, ``media://`` cannot be resolved,
            or the payload is empty or exceeds ``policy.max_attachment_bytes``.
        FileNotFoundError: If a referenced path or media blob does not exist.
    """
    policy = get_policy(session)
    kind_tag, payload = _coerce_attachment(item)

    if kind_tag == "block":
        block: MediaBlock = payload
        if block.uri.startswith(SCHEME):
            media_id = parse_media_uri(block.uri)
            if media_id is None:
                raise ValueError(f"invalid media URI: {block.uri!r}")
        else:
            media_id = None
        if media_id is None:
            # External http(s):// or pre-encoded data: MediaBlock passes through unchanged.
            return IngestedAttachment(
                blocks=(block,),
                ref=None,
                label=str(block.meta.get("name") or block.uri[:48]),
                kind="external",
                summary=block.mime,
            )
        store = session.resources.get("media")
        if store is None:
            raise ValueError(f"cannot resolve {block.uri!r}: no media store configured on session")
        ref, data = await asyncio.to_thread(
            _load_stored_media, store, media_id, block.uri, block.mime, policy.max_attachment_bytes
        )
        label = str(block.meta.get("name") or ref.name or block.uri)
        return await asyncio.to_thread(
            _stage_payload, data, ref.mime or block.mime, label, session, block.uri
        )

    if kind_tag == "bytes":
        data, mime, name = payload
        label = Path(name).name if name else "attachment"
        return await asyncio.to_thread(_stage_payload, data, mime, label, session, label)

    # Path or media:// URI string.
    raw_path: str = payload
    if raw_path.startswith(SCHEME):
        media_id = parse_media_uri(raw_path)
        if media_id is None:
            raise ValueError(f"invalid media URI: {raw_path!r}")
        store = session.resources.get("media")
        if store is None:
            raise ValueError(f"cannot resolve {raw_path!r}: no media store configured on session")
        ref, data = await asyncio.to_thread(
            _load_stored_media, store, media_id, raw_path, "", policy.max_attachment_bytes
        )
        label = ref.name or raw_path
        return await asyncio.to_thread(_stage_payload, data, ref.mime, label, session, raw_path)

    if is_remote_url(raw_path):
        raise ValueError(
            f"remote URL {raw_path!r} is not fetched automatically; pass a MediaBlock directly to forward an external URL"
        )

    sandbox = session.resources.get("sandbox") if sandbox_check else None
    if sandbox is not None:
        # Stat locally before reading when the sandbox exposes _resolve so oversized
        # files fail fast without buffering into memory.
        if hasattr(sandbox, "_resolve"):
            resolved = sandbox._resolve(raw_path)
            size = await asyncio.to_thread(_stat_regular_file, resolved)
            if size > policy.max_attachment_bytes:
                raise ValueError(
                    f"attachment {resolved.name!r} ({format_bytes(size)}) exceeds limit "
                    f"({format_bytes(policy.max_attachment_bytes)})"
                )
        data = await sandbox.read(raw_path)
    else:
        path = Path(raw_path).expanduser()
        size = await asyncio.to_thread(_stat_regular_file, path)
        if size > policy.max_attachment_bytes:
            raise ValueError(
                f"attachment {path.name!r} ({format_bytes(size)}) exceeds limit "
                f"({format_bytes(policy.max_attachment_bytes)})"
            )
        data = await asyncio.to_thread(path.read_bytes)

    label = Path(raw_path).name or raw_path
    return await asyncio.to_thread(_stage_payload, data, "", label, session, raw_path)


async def resolve_at_attachments(
    text: str,
    session: Session,
) -> tuple[list[IngestedAttachment], list[str]]:
    """Auto-attach multimodal/rich-document ``@path`` mentions found in ``text``.

    Plain code and text files (such as ``@main.py`` or ``@README.md``) are
    intentionally left untouched so the agent reads them via ``read_file``.

    Args:
        text: Raw user prompt text scanned for ``@path`` tokens.
        session: Active ``Session`` providing workspace/sandbox confinement and
            the media store.

    Returns:
        Pair ``(ingested, warnings)`` where ``warnings`` records non-fatal load
        failures for files that matched a rich extension.
    """
    mentions = extract_at_mentions(text)
    if not mentions:
        return [], []

    sandbox = session.resources.get("sandbox")
    local_root = getattr(sandbox, "root", None)
    if isinstance(local_root, Path):
        root = local_root.resolve()
    elif sandbox is None:
        root = Path.cwd().resolve()
    else:
        root = None

    ingested: list[IngestedAttachment] = []
    warnings: list[str] = []
    seen_targets: set[str] = set()

    for raw in mentions:
        if is_remote_url(raw):
            continue
        if root is not None:
            resolved = resolve_workspace_path(raw, root)
            if resolved is None:
                continue
            if not is_rich_attachment(name=resolved.name):
                continue
            key = str(resolved)
            if key in seen_targets:
                continue
            seen_targets.add(key)
            rel = str(resolved.relative_to(root))
            try:
                ingested.append(await ingest_attachment(rel if sandbox is not None else resolved, session, sandbox_check=sandbox is not None))
            except Exception as error:
                warnings.append(f"could not attach @{raw}: {error}")
        else:
            # Non-local sandbox (e.g., DockerSandbox): only probe rich extensions.
            candidate = raw if is_rich_attachment(name=raw) else raw.rstrip(TRAILING_PUNCT)
            if not is_rich_attachment(name=candidate) or candidate in seen_targets:
                continue
            seen_targets.add(candidate)
            try:
                ingested.append(await ingest_attachment(candidate, session, sandbox_check=True))
            except FileNotFoundError:
                continue
            except Exception as error:
                warnings.append(f"could not attach @{candidate}: {error}")

    return ingested, warnings


async def build_user_message(
    prompt: str | Sequence[Block],
    session: Session,
    attachments: Sequence[AttachmentInput] = (),
    *,
    sandbox_check: bool = False,
) -> Message:
    """Build a user ``Message`` from ``prompt`` and staged ``attachments``.

    Attachment blocks precede the prompt text block so ``RewindCommand`` can
    still identify the user's typed text as the trailing ``TextBlock``.

    Args:
        prompt: User text prompt or explicit ``Sequence[Block]``.
        session: Active ``Session`` used to stage attachments.
        attachments: Ordered sequence of attachments ingested before ``prompt``.
        sandbox_check: Whether filesystem paths in ``attachments`` must be read
            through ``session.resources["sandbox"]`` when mounted.

    Returns:
        Assembled ``Message`` with role ``"user"``.

    Raises:
        TypeError: If ``prompt`` is raw bytes or contains a non-``Block`` item.
    """
    if isinstance(prompt, (bytes, bytearray)):
        raise TypeError("prompt must be str or Sequence[Block], not bytes")
    if isinstance(attachments, (str, bytes, bytearray, os.PathLike)):
        raise TypeError(
            "attachments must be a sequence of attachment items, not a single path or bytes"
        )

    blocks: list[Block] = []
    for item in attachments:
        ingested = await ingest_attachment(item, session, sandbox_check=sandbox_check)
        blocks.extend(ingested.blocks)

    if isinstance(prompt, str):
        if prompt or not blocks:
            blocks.append(TextBlock(prompt))
    else:
        prompt_blocks = tuple(prompt)
        for block in prompt_blocks:
            if not isinstance(block, Block):
                raise TypeError(
                    f"prompt blocks must be Block instances, got {type(block).__name__}"
                )
        blocks.extend(prompt_blocks)
        if not blocks:
            blocks.append(TextBlock(""))

    return Message("user", tuple(blocks))
