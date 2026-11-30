"""Immutable result schema returned by ``Search`` backends."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SearchHit:
    """Single matched text passage with its originating source identifier.

    Attributes:
        source: Source location label (for example, a file path).
        text: Matched passage content.
    """

    source: str
    text: str
