"""MIME type sniffing, filename classification, and rich-attachment checks.

Provides header-based magic-byte detection (including on-disk ZIP central
directory inspection for OOXML Office archives), canonical MIME resolution, and
modality helpers shared by media ingestion, tools, search indexing, and Web UI
security checks.
"""

from __future__ import annotations

import io
import mimetypes
import zipfile
from pathlib import Path

# Supported rich-attachment extensions grouped by modality.
IMAGE_EXTS: frozenset[str] = frozenset(
    {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
)
VIDEO_EXTS: frozenset[str] = frozenset(
    {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v"}
)
DOCUMENT_EXTS: frozenset[str] = frozenset({".pdf", ".docx", ".pptx", ".xlsx"})
RICH_EXTS: frozenset[str] = IMAGE_EXTS | VIDEO_EXTS | DOCUMENT_EXTS

# Raster image types safe to serve inline in the Web UI under strict CSP.
SAFE_INLINE_IMAGE_MIMES: frozenset[str] = frozenset(
    {"image/png", "image/jpeg", "image/webp", "image/gif", "image/bmp"}
)

# Canonical extension-to-MIME mapping for supported multimodal and document files.
EXT_TO_MIME: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
    ".mkv": "video/x-matroska",
    ".avi": "video/x-msvideo",
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}

# Canonical MIME types routed through the structured document parsers.
DOCUMENT_MIMES: frozenset[str] = frozenset(
    {
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }
)

# Valid DIB header sizes (bytes) for Windows / OS/2 BMP bitmaps.
_BMP_DIB_SIZES: frozenset[int] = frozenset({12, 16, 40, 52, 56, 64, 108, 124})


def is_document_suffix(suffix: str) -> bool:
    """Return ``True`` if ``suffix`` names a supported rich document format.

    Args:
        suffix: File extension with leading dot (case-insensitive).

    Returns:
        ``True`` for ``.pdf``, ``.docx``, ``.pptx``, and ``.xlsx``; else ``False``.
    """
    return suffix.lower() in DOCUMENT_EXTS


def _sniff_ooxml(source: io.BytesIO | Path) -> str:
    """Distinguish docx, pptx, and xlsx containers from a ZIP archive.

    Args:
        source: In-memory ``BytesIO`` buffer or filesystem ``Path`` to inspect.

    Returns:
        Canonical OOXML MIME type when a known entry exists, otherwise
        ``"application/octet-stream"``.
    """
    try:
        with zipfile.ZipFile(source) as archive:
            names = set(archive.namelist())
    except (OSError, zipfile.BadZipFile, ValueError, EOFError):
        return "application/octet-stream"
    if "word/document.xml" in names:
        return EXT_TO_MIME[".docx"]
    if "ppt/presentation.xml" in names:
        return EXT_TO_MIME[".pptx"]
    if "xl/workbook.xml" in names:
        return EXT_TO_MIME[".xlsx"]
    return "application/octet-stream"


def sniff_mime(data: bytes) -> str:
    """Infer MIME type from leading magic bytes when metadata is unavailable.

    Args:
        data: Leading bytes (or complete payload) to inspect.

    Returns:
        Detected lowercase MIME string, or ``"application/octet-stream"`` when
        no signature matches.
    """
    if not data:
        return "application/octet-stream"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    # Validate reserved zero bytes, pixel-offset bounds, and DIB header size so
    # arbitrary text starting with "BM" is not misclassified as a BMP image.
    if len(data) >= 18 and data[:2] == b"BM" and data[6:10] == b"\x00\x00\x00\x00":
        file_size = int.from_bytes(data[2:6], "little")
        offset = int.from_bytes(data[10:14], "little")
        dib_size = int.from_bytes(data[14:18], "little")
        if dib_size in _BMP_DIB_SIZES and offset >= 14 + dib_size and (file_size == 0 or file_size >= offset):
            return "image/bmp"
    if data.startswith((b"II*\x00", b"MM\x00*")):
        return "image/tiff"
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    # Disambiguate ISO Base Media (ftyp) brands across MP4, MOV, M4A, AVIF, and HEIC.
    if len(data) >= 12 and data[4:8] == b"ftyp":
        box_size = int.from_bytes(data[:4], "big")
        brand = data[8:12]
        if box_size <= 4096 and all(0x20 <= b <= 0x7E for b in brand):
            if brand in (b"M4A ", b"M4B ", b"M4P "):
                return "audio/mp4"
            if brand in (b"avif", b"avis"):
                return "image/avif"
            if brand in (b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1"):
                return "image/heic"
            if brand == b"qt  ":
                return "video/quicktime"
            return "video/mp4"
    # EBML header shared by WebM and Matroska containers.
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        head = data[:64].lower()
        return "video/webm" if b"webm" in head else "video/x-matroska"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"AVI ":
        return "video/x-msvideo"
    if data.startswith(b"PK\x03\x04"):
        # Inspect OOXML container entries to distinguish docx / pptx / xlsx.
        return _sniff_ooxml(io.BytesIO(data))
    return "application/octet-stream"


def detect_file_mime(path: Path, name: str = "", hint: str = "") -> str:
    """Detect a file's MIME type by reading only leading header bytes on disk.

    Inspects the ZIP central directory directly on disk for OOXML archives so
    large ``.docx``/``.pptx``/``.xlsx`` files do not need to be loaded into memory.

    Args:
        path: Filesystem path to an existing file on disk.
        name: Optional display filename or extension hint.
        hint: Optional caller-supplied MIME hint (e.g., HTTP ``Content-Type``).

    Returns:
        Canonical lowercase MIME type string.
    """
    effective_name = name or path.name
    with path.open("rb") as handle:
        head = handle.read(4096)
    sniffed = sniff_mime(head) if head else "application/octet-stream"
    if sniffed == "application/octet-stream" and head.startswith(b"PK\x03\x04"):
        sniffed = _sniff_ooxml(path)
    if sniffed != "application/octet-stream":
        if sniffed == "video/mp4" and Path(effective_name).suffix.lower() == ".mov":
            return "video/quicktime"
        return sniffed
    return detect_mime(b"", name=effective_name, hint=hint)


def detect_mime(data: bytes = b"", name: str = "", hint: str = "") -> str:
    """Resolve the canonical MIME type from magic bytes, filename, and hint.

    Args:
        data: Optional raw payload bytes for magic-byte sniffing.
        name: Optional filename or path whose suffix provides a type hint.
        hint: Optional caller-supplied MIME string (e.g., HTTP Content-Type).

    Returns:
        Lowercase MIME string without parameters (e.g., ``"image/png"``).
    """
    clean_hint = hint.split(";", 1)[0].strip().lower() if hint else ""
    sniffed = sniff_mime(data) if data else "application/octet-stream"
    if sniffed != "application/octet-stream":
        # Prefer verified magic bytes for containers/images/PDFs; keep QuickTime vs MP4
        # extension hint when ftyp brand is generic.
        if sniffed == "video/mp4" and Path(name).suffix.lower() == ".mov":
            return "video/quicktime"
        return sniffed
    suffix = Path(name).suffix.lower() if name else ""
    if suffix in EXT_TO_MIME:
        return EXT_TO_MIME[suffix]
    if clean_hint and clean_hint != "application/octet-stream":
        return clean_hint
    if name:
        guessed, _ = mimetypes.guess_type(name)
        if guessed:
            return guessed.lower()
    return "application/octet-stream"


def classify_media(mime: str, name: str = "") -> str:
    """Classify an asset into ``image``, ``video``, ``document``, ``audio``, ``text``, or ``other``.

    Args:
        mime: MIME media type (optional parameters after ``;`` are ignored).
        name: Optional filename used as an extension fallback when ``mime`` is
            generic.

    Returns:
        High-level modality string used by ingestion and UI rendering.
    """
    clean = mime.split(";", 1)[0].strip().lower() if mime else ""
    suffix = Path(name).suffix.lower() if name else ""
    # Treat SVG as non-image XML so active script content is never sent/served as raster.
    if clean == "image/svg+xml":
        return "text"
    if clean.startswith("image/"):
        return "image"
    if clean.startswith("video/"):
        return "video"
    if clean in DOCUMENT_MIMES or suffix in DOCUMENT_EXTS:
        return "document"
    if clean.startswith("audio/"):
        return "audio"
    if suffix in IMAGE_EXTS:
        return "image"
    if suffix in VIDEO_EXTS:
        return "video"
    if clean.startswith("text/") or clean in {"application/json", "application/xml"}:
        return "text"
    return "other"


def is_rich_attachment(name: str = "", mime: str = "") -> bool:
    """Return ``True`` for multimodal or rich-document files auto-attached by CLI/Web.

    Plain text and source code files return ``False`` so they remain path
    references read through ``read_file``.

    Args:
        name: Optional filename or path string.
        mime: Optional detected or declared MIME type.

    Returns:
        ``True`` when the asset classifies as ``"image"``, ``"video"``, or
        ``"document"``.
    """
    return classify_media(mime, name) in {"image", "video", "document"}
