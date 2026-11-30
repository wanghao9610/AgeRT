"""Abstract contract for recorded agent sessions and turn-based slicing."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from .schema import Checkpoint

if TYPE_CHECKING:
    from agert.core.message import Message


class Replay(ABC):
    """Abstract interface over a recorded session trace.

    Implementations support slicing a recording up to a specific turn boundary
    and materializing the resulting session state as a ``Checkpoint``.
    """

    @abstractmethod
    def prefix(self, turn: int) -> Replay:
        """Return a new recording truncated at the end of ``turn``.

        Args:
            turn: Target turn index to truncate after; ``0`` denotes the state
                prior to the first model call.

        Returns:
            Recording view containing only events up to ``turn``.
        """

    @abstractmethod
    def checkpoint(self) -> Checkpoint:
        """Return the reconstructed session state at the end of this recording.

        Returns:
            ``Checkpoint`` snapshot derived from the final recorded turn, or a
            default empty ``Checkpoint`` if no turns completed.
        """

    def messages(self) -> list[Message]:
        """Return the checkpointed conversation messages as a mutable list.

        Returns:
            List copy of the ``Message`` objects stored in ``checkpoint()``.
        """
        return list(self.checkpoint().messages)
