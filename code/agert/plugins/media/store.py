"""Content-addressed filesystem store for binary media payloads."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from typing import TYPE_CHECKING

from agert.core.registry import MEDIAS
from agert.utils.files.persistence import write_atomic
from agert.utils.media.mime import detect_file_mime

from .base import Media
from .schema import MediaRef

if TYPE_CHECKING:
    import os

# URI scheme prefix identifying assets managed by MediaStore.
SCHEME: str = "media://"
# Canonical 64-character lowercase SHA-256 hex digest validator.
_HEX_RE = re.compile(r"[0-9a-f]{64}")


def parse_media_uri(uri: str) -> str | None:
    """Extract and validate a SHA-256 media ID from a ``media://`` URI.

    Args:
        uri: Candidate URI string.

    Returns:
        64-character lowercase hex ID when ``uri`` is a valid ``media://`` URI,
        otherwise ``None``.
    """
    if not isinstance(uri, str) or not uri.startswith(SCHEME):
        return None
    media_id = uri[len(SCHEME) :]
    return media_id if _HEX_RE.fullmatch(media_id) else None


def store_put(store: Media, data: bytes, mime: str, *, name: str = "") -> MediaRef:
    """Store ``data`` in ``store``, forwarding ``name`` when supported.

    Args:
        store: Target ``Media`` backend (``MediaStore`` or custom implementation).
        data: Raw binary payload to persist.
        mime: MIME media type associated with ``data``.
        name: Optional original filename forwarded when ``store`` is a
            ``MediaStore``.

    Returns:
        ``MediaRef`` pointing to the stored asset.
    """
    if isinstance(store, MediaStore):
        return store.put(data, mime, name=name)
    return store.put(data, mime)


@MEDIAS.register("store")
class MediaStore(Media):
    """Filesystem-backed ``Media`` store keyed by SHA-256 content digest.

    Registered under ``"store"`` in ``MEDIAS``. Storing blobs under their
    SHA-256 hash automatically deduplicates identical media payloads and keeps
    session message history compact. Sidecar metadata files (``<id>.json``)
    preserve MIME types and optional filenames for ``media://`` tool lookups and
    authenticated Web UI previews.

    Attributes:
        root: Directory where content-addressed media files are persisted.
    """

    def __init__(self, root: str | os.PathLike[str]) -> None:
        """Initialize a media store rooted at the given directory path.

        Args:
            root: Directory path under which content-addressed files are saved.
        """
        self.root: Path = Path(root).expanduser()

    def put(self, data: bytes, mime: str, *, name: str = "") -> MediaRef:
        """Persist ``data`` under its SHA-256 digest and return a ``MediaRef``.

        Args:
            data: Raw binary bytes to store.
            mime: MIME type associated with the binary payload.
            name: Optional original filename stored in sidecar metadata.

        Returns:
            ``MediaRef`` pointing to the stored asset with a ``media://`` URI.
        """
        media_id = hashlib.sha256(data).hexdigest()
        blob = self._path(media_id)
        meta = self._meta_path(media_id)
        # Skip writing blob if an identical content-addressed file already exists.
        if not blob.exists():
            write_atomic(blob, data)
        name = Path(name).name if name else ""
        # Write sidecar metadata if absent, or enrich with a filename when missing.
        if not meta.exists():
            payload = {"mime": mime, "name": name, "size": len(data)}
            write_atomic(meta, json.dumps(payload, ensure_ascii=False).encode("utf-8"))
        elif name:
            try:
                existing = json.loads(meta.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                existing = {}
            if not isinstance(existing, dict):
                existing = {}
            if not existing.get("name"):
                existing.update(mime=existing.get("mime") or mime, name=name, size=len(data))
                write_atomic(meta, json.dumps(existing, ensure_ascii=False).encode("utf-8"))
        return MediaRef(media_id, SCHEME + media_id, mime, name, len(data))

    def get(self, media_id: str) -> bytes:
        """Read and return the raw bytes stored for ``media_id``.

        Args:
            media_id: 64-character lowercase hexadecimal SHA-256 digest.

        Returns:
            Stored binary payload bytes.

        Raises:
            ValueError: If ``media_id`` is not a valid SHA-256 hex digest.
            FileNotFoundError: If no file exists for ``media_id``.
        """
        return self._path(media_id).read_bytes()

    def exists(self, media_id: str) -> bool:
        """Return ``True`` if a validated ``media_id`` blob exists in the store.

        Args:
            media_id: 64-character lowercase hexadecimal SHA-256 digest.

        Returns:
            ``True`` when the corresponding content file exists on disk.

        Raises:
            ValueError: If ``media_id`` is not a valid SHA-256 hex digest.
        """
        return self._path(media_id).is_file()

    def path(self, media_id: str) -> Path:
        """Return the validated filesystem path of an existing stored blob.

        Args:
            media_id: 64-character lowercase hexadecimal SHA-256 digest.

        Returns:
            Resolved ``Path`` to the stored blob beneath ``self.root``.

        Raises:
            ValueError: If ``media_id`` is malformed.
            FileNotFoundError: If the blob does not exist in ``self.root``.
        """
        target = self._path(media_id)
        if not target.is_file():
            raise FileNotFoundError(f"media not found: {SCHEME}{media_id}")
        return target

    def stat(self, media_id: str) -> MediaRef:
        """Return ``MediaRef`` metadata for an existing ``media_id``.

        Falls back to magic-byte MIME detection if the blob predates sidecar
        metadata files.

        Args:
            media_id: 64-character lowercase hexadecimal SHA-256 digest.

        Returns:
            ``MediaRef`` populated with MIME type, optional original filename,
            and byte size.

        Raises:
            ValueError: If ``media_id`` is malformed.
            FileNotFoundError: If the blob does not exist in ``self.root``.
        """
        blob = self.path(media_id)
        meta = self._meta_path(media_id)
        size = blob.stat().st_size
        if meta.is_file():
            try:
                info = json.loads(meta.read_text(encoding="utf-8"))
                if isinstance(info, dict):
                    mime = str(info.get("mime") or "")
                    name = str(info.get("name") or "")
                    if mime:
                        return MediaRef(media_id, SCHEME + media_id, mime, name, size)
            except (OSError, ValueError):
                pass
        # Fallback for legacy blobs without sidecar metadata.
        mime = detect_file_mime(blob)
        return MediaRef(media_id, SCHEME + media_id, mime, "", size)

    def _path(self, media_id: str) -> Path:
        """Validate ``media_id`` and resolve its blob path inside ``self.root``.

        Args:
            media_id: Candidate media identifier to validate.

        Returns:
            Resolved ``Path`` beneath ``self.root``.

        Raises:
            ValueError: If ``media_id`` fails the 64-hex-digit check, preventing
                path traversal outside ``self.root``.
        """
        # Reject anything other than a canonical SHA-256 hex digest to prevent
        # path traversal via crafted media IDs.
        if not _HEX_RE.fullmatch(media_id):
            raise ValueError(f"invalid media id: {media_id!r}")
        return self.root / media_id

    def _meta_path(self, media_id: str) -> Path:
        """Validate ``media_id`` and resolve its sidecar JSON metadata path.

        Args:
            media_id: Candidate media identifier to validate.

        Returns:
            Resolved ``Path`` for the ``<media_id>.json`` sidecar file.

        Raises:
            ValueError: If ``media_id`` fails the 64-hex-digit check.
        """
        return self._path(media_id).with_suffix(".json")
