"""Abstract contract for out-of-band media byte stores."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .schema import MediaRef


class Media(ABC):
    """Abstract storage interface for binary media payloads referenced by ID."""

    @abstractmethod
    def put(self, data: bytes, mime: str) -> MediaRef:
        """Persist raw media bytes and return an immutable reference.

        Args:
            data: Raw binary payload to store.
            mime: MIME type describing ``data`` (e.g., ``"image/png"``).

        Returns:
            ``MediaRef`` containing the assigned identifier, URI, and MIME type.
        """

    @abstractmethod
    def get(self, media_id: str) -> bytes:
        """Load the raw media bytes previously stored under ``media_id``.

        Args:
            media_id: Store identifier returned in ``MediaRef.id``.

        Returns:
            Raw binary payload associated with ``media_id``.
        """
