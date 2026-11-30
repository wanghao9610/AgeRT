"""Immutable data schemas for media storage, policies, and staged ingestion."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from agert.utils.media.documents import (
    DocumentUnit as DocumentUnit,
    ParsedDocument as ParsedDocument,
)
from agert.utils.media.images import ImageInfo as ImageInfo
from agert.utils.media.videos import (
    VideoFrame as VideoFrame,
    VideoMeta as VideoMeta,
)

if TYPE_CHECKING:
    from agert.core.message.base import Block


@dataclass(frozen=True)
class MediaRef:
    """Reference to a binary payload persisted in a ``Media`` store.

    Attributes:
        id: Content identifier (SHA-256 hex digest) within the media store.
        uri: Store-scoped URI pointing to the asset (e.g., ``media://<id>``).
        mime: MIME media type of the stored bytes (e.g., ``"image/png"``).
        name: Optional original filename associated with the asset.
        size: Raw byte length of the stored payload (0 when unknown).
    """

    id: str
    uri: str
    mime: str
    name: str = ""
    size: int = 0


@dataclass(frozen=True)
class MediaPolicy:
    """Runtime policy governing image resizing, video delivery, and staging.

    Attributes:
        max_image_edge: Longest-side pixel cap applied to images sent to models.
        max_frame_edge: Longest-side pixel cap applied to extracted video frames.
        max_video_bytes: Maximum video size for native ``video_url`` base64
            transmission before falling back to client-side frame extraction.
        inline_video_seconds: Maximum duration (seconds) for direct native video
            injection; longer videos inject overview frames plus a reference.
        video_frames: Default frame count for video overview/fallback sampling.
        inline_doc_pages: Maximum unit (page/slide/sheet) count for full inline
            document expansion on direct attachment.
        inline_doc_chars: Maximum character count for full inline document
            expansion on direct attachment.
        max_attachment_bytes: Maximum accepted byte length for one attachment.
    """

    max_image_edge: int = 2048
    max_frame_edge: int = 1280
    max_video_bytes: int = 20 * 1024 * 1024
    inline_video_seconds: float = 30.0
    video_frames: int = 8
    inline_doc_pages: int = 5
    inline_doc_chars: int = 12000
    max_attachment_bytes: int = 100 * 1024 * 1024


@dataclass(frozen=True)
class Attachment:
    """In-memory attachment payload accepted by SDK and ingestion APIs.

    Attributes:
        data: Raw file bytes.
        mime: Optional MIME type hint (auto-detected when omitted).
        name: Optional display filename or extension hint.
    """

    data: bytes
    mime: str = ""
    name: str = ""


@dataclass(frozen=True)
class IngestedAttachment:
    """Result of staging one attachment through the media ingestion pipeline.

    Attributes:
        blocks: Ordered content blocks injected into the user message.
        ref: Backing ``MediaRef`` when stored in ``MediaStore``, else ``None``.
        label: Human-readable filename or descriptor shown in UI feedback.
        kind: High-level category (``"image"``, ``"video"``, ``"document"``,
            ``"audio"``, ``"text"``, or ``"external"``).
        summary: Short status description (e.g., dimensions, page count, mode).
    """

    blocks: tuple[Block, ...]
    ref: MediaRef | None
    label: str
    kind: str
    summary: str = ""


__all__ = [
    "Attachment",
    "DocumentUnit",
    "ImageInfo",
    "IngestedAttachment",
    "MediaPolicy",
    "MediaRef",
    "ParsedDocument",
    "VideoFrame",
    "VideoMeta",
]
