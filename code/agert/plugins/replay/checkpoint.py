"""Session state restoration helpers for replaying recorded runs."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agert.core.session.base import Session

    from .base import Replay


def restore(session: Session, replay: Replay) -> None:
    """Populate a session's messages, turn, usage, and tool-call count from replay.

    Args:
        session: Target ``Session`` instance to hydrate prior to execution.
        replay: Recording from which the terminal ``Checkpoint`` is extracted.
    """
    state = replay.checkpoint()
    # Replace elements in place so references to session.messages remain valid
    # and the immutable tuple from Checkpoint is stored as a mutable list.
    session.messages[:] = state.messages
    session.turn = state.turn
    session.usage = state.usage
    session.tool_calls = state.tool_calls
