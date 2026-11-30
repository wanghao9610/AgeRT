"""Media storage, preprocessing, and staged delivery plugin configuration.

Defines ``MediaPluginConfig`` for offloading binary media and rich documents
into a content-addressed ``MediaStore``, preprocessing images/videos on outgoing
model requests, and controlling staged direct-attachment expansion.
"""

from __future__ import annotations

from dataclasses import dataclass

from agert.core.config import Config


@dataclass(kw_only=True)
class MediaPluginConfig(Config):
    """Plugin configuration for content-addressed media storage and delivery.

    Attributes:
        type: Registry key identifying the media plugin (``"media"``).
        root: Optional directory path where stored media blobs persist across
            sessions. When ``None`` or empty, each session creates a temporary
            directory and cleans it up on close.
        max_image_edge: Maximum longest-side resolution (pixels) for images sent
            to models; originals remain untouched in storage for lossless crops.
        max_frame_edge: Maximum longest-side resolution (pixels) for extracted
            video frames.
        max_video_bytes: Maximum raw video byte size eligible for native
            ``video_url`` base64 delivery; larger videos fall back to frame
            extraction.
        inline_video_seconds: Maximum duration (seconds) for direct native
            video injection; longer videos inject overview frames plus a
            ``media://`` reference for targeted inspection via ``read_video``.
        video_frames: Default number of uniformly sampled overview/fallback
            frames extracted from a video.
        inline_doc_pages: Maximum page/slide/sheet count for full direct text
            expansion of attached documents before switching to outline/preview.
        inline_doc_chars: Maximum character count for full direct text expansion
            of attached documents.
        max_attachment_bytes: Upper size limit in bytes accepted for a single
            uploaded or attached file.
    """

    type: str = "media"
    # Persistent directory for blobs, or None/empty for a session-scoped temp directory.
    root: str | None = None
    # Longest-side pixel cap for images sent to models (stored originals stay intact).
    max_image_edge: int = 2048
    # Longest-side pixel cap for extracted video frames.
    max_frame_edge: int = 1280
    # Raw video byte limit eligible for native base64 delivery before frame fallback.
    max_video_bytes: int = 20 * 1024 * 1024
    # Duration threshold (seconds) separating direct native video vs overview frames.
    inline_video_seconds: float = 30.0
    # Default number of uniformly sampled overview or fallback video frames.
    video_frames: int = 8
    # Maximum document units (pages/slides/sheets) expanded inline on direct attachment.
    inline_doc_pages: int = 5
    # Maximum extracted characters expanded inline before switching to outline/preview.
    inline_doc_chars: int = 12000
    # Hard byte-size cap accepted for any single uploaded or attached file.
    max_attachment_bytes: int = 100 * 1024 * 1024
