"""Stateless MIME detection, image/video preprocessing, and document parsing utilities.

Re-exports shared media helpers from four focused submodules:

- ``mime``: Magic-byte sniffing, OOXML inspection, and rich-attachment classification.
- ``images``: Upright EXIF inspection, model-bound downscaling, and lossless-source cropping.
- ``videos``: Metadata probing and timestamped frame extraction (PyAV / OpenCV).
- ``documents``: PDF, Office (``.docx``/``.pptx``/``.xlsx``), and plain-text parsing plus PDF rendering.
"""

from .documents import DocumentUnit, ParsedDocument, extract_document, extract_document_text, render_pdf_pages
from .images import ImageInfo, crop_image, inspect_image, prepare_image_for_model
from .mime import (
    DOCUMENT_EXTS,
    DOCUMENT_MIMES,
    EXT_TO_MIME,
    IMAGE_EXTS,
    RICH_EXTS,
    SAFE_INLINE_IMAGE_MIMES,
    VIDEO_EXTS,
    classify_media,
    detect_file_mime,
    detect_mime,
    is_document_suffix,
    is_rich_attachment,
    sniff_mime,
)
from .videos import VideoFrame, VideoMeta, extract_video_frames, inspect_video

__all__ = [
    "DOCUMENT_EXTS",
    "DOCUMENT_MIMES",
    "EXT_TO_MIME",
    "IMAGE_EXTS",
    "RICH_EXTS",
    "SAFE_INLINE_IMAGE_MIMES",
    "VIDEO_EXTS",
    "DocumentUnit",
    "ImageInfo",
    "ParsedDocument",
    "VideoFrame",
    "VideoMeta",
    "classify_media",
    "crop_image",
    "detect_file_mime",
    "detect_mime",
    "extract_document",
    "extract_document_text",
    "extract_video_frames",
    "inspect_image",
    "inspect_video",
    "is_document_suffix",
    "is_rich_attachment",
    "prepare_image_for_model",
    "render_pdf_pages",
    "sniff_mime",
]
