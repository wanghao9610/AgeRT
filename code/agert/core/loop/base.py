"""Abstract execution loop contract driving a ``Session`` across turns."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agert.core.message import Message
    from agert.core.session.base import Session


class Loop(ABC):
    """Abstract base class for multi-turn session execution strategies."""

    @abstractmethod
    async def run(self, session: Session) -> Message:
        """Drive ``session`` until the loop's termination condition is met.

        Args:
            session: Opened ``Session`` whose ``step`` method advances turns.

        Returns:
            Final assistant ``Message`` produced before termination.
        """
        ...
