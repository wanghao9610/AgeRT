"""Content-addressed media storage, preprocessing, and staged ingestion package.

Provides ``MediaPlugin`` and ``MediaHook`` to store binary attachments and rich
documents out-of-band in ``MediaStore`` (under ``media://`` URIs) and expand
them into model-ready inline payloads on outgoing requests, alongside document,
image, and video helpers and the shared ``ingest_attachment``,
``resolve_at_attachments``, and ``build_user_message`` pipeline.
"""

from agert.utils.files.paths import extract_at_mentions

from .base import Media
from .ingest import (
    AttachmentInput,
    build_user_message,
    ingest_attachment,
    resolve_at_attachments,
    supports_native_video,
)
from .plugin import MediaHook, MediaPlugin
from .schema import (
    Attachment,
    DocumentUnit,
    ImageInfo,
    IngestedAttachment,
    MediaPolicy,
    MediaRef,
    ParsedDocument,
    VideoFrame,
    VideoMeta,
)
from .store import SCHEME, MediaStore, parse_media_uri

__all__ = [
    "SCHEME",
    "Attachment",
    "AttachmentInput",
    "DocumentUnit",
    "ImageInfo",
    "IngestedAttachment",
    "Media",
    "MediaHook",
    "MediaPlugin",
    "MediaPolicy",
    "MediaRef",
    "MediaStore",
    "ParsedDocument",
    "VideoFrame",
    "VideoMeta",
    "build_user_message",
    "extract_at_mentions",
    "ingest_attachment",
    "parse_media_uri",
    "resolve_at_attachments",
    "supports_native_video",
]
