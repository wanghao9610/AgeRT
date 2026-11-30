"""Immutable reference schema for stored binary media assets."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MediaRef:
    """Reference to a binary payload persisted in a ``Media`` store.

    Attributes:
        id: Content identifier (SHA-256 hex digest) within the media store.
        uri: Store-scoped URI pointing to the asset (e.g., ``media://<id>``).
        mime: MIME media type of the stored bytes (e.g., ``"image/png"``).
    """

    id: str
    uri: str
    mime: str
