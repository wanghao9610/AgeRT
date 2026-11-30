"""Content-addressed filesystem store for binary media payloads."""

from __future__ import annotations

import hashlib
from pathlib import Path
import re
from typing import TYPE_CHECKING

from agert.utils.files.persistence import write_atomic

from .base import Media
from .schema import MediaRef

if TYPE_CHECKING:
    import os

# URI scheme prefix identifying assets managed by MediaStore.
SCHEME: str = "media://"


class MediaStore(Media):
    """Filesystem-backed ``Media`` store keyed by SHA-256 content digest.

    Storing blobs under their SHA-256 hash automatically deduplicates identical
    media payloads and keeps session message history compact.

    Attributes:
        root: Directory where content-addressed media files are persisted.
    """

    def __init__(self, root: str | os.PathLike[str]) -> None:
        """Initialize a media store rooted at the given directory path.

        Args:
            root: Directory path under which content-addressed files are saved.
        """
        self.root: Path = Path(root)

    def put(self, data: bytes, mime: str) -> MediaRef:
        """Persist ``data`` under its SHA-256 digest and return a ``MediaRef``.

        Args:
            data: Raw binary bytes to store.
            mime: MIME type associated with the binary payload.

        Returns:
            ``MediaRef`` pointing to the stored asset with a ``media://`` URI.
        """
        media_id = hashlib.sha256(data).hexdigest()
        path = self._path(media_id)
        # Skip writing if an identical content-addressed blob already exists.
        if not path.exists():
            write_atomic(path, data)
        return MediaRef(media_id, SCHEME + media_id, mime)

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

    def _path(self, media_id: str) -> Path:
        """Validate ``media_id`` and resolve its path inside ``self.root``.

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
        if not re.fullmatch(r"[0-9a-f]{64}", media_id):
            raise ValueError(f"invalid media id: {media_id!r}")
        return self.root / media_id
