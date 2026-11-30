"""Abstract content-block contract for structured ``Message`` payloads."""

from __future__ import annotations

from abc import ABC, abstractmethod


class Block(ABC):
    """A part of a message's content. Subclasses are frozen dataclasses."""

    @property
    @abstractmethod
    def kind(self) -> str:
        """Name of the block type in its dict form."""
