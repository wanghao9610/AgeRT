"""JSONL-backed event tape implementing the ``Replay`` session contract."""

from __future__ import annotations

from typing import TYPE_CHECKING

from agert.core.hook import HookPoint
from agert.core.message import Message
from agert.core.model.schema import Usage
from agert.core.session import Event
from agert.utils.files.persistence import read_jsonl

from .base import Replay
from .schema import Checkpoint

if TYPE_CHECKING:
    from collections.abc import Iterable
    import os


class Tape(Replay):
    """Immutable sequence of recorded ``Event`` entries for a single session.

    Attributes:
        events: Ordered tuple of ``Event`` objects belonging to the session.
    """

    def __init__(self, events: Iterable[Event]) -> None:
        """Initialize a tape from an iterable of session events.

        Args:
            events: Chronological sequence of ``Event`` records to freeze into
                the tape.
        """
        self.events: tuple[Event, ...] = tuple(events)

    @classmethod
    def load(cls, path: str | os.PathLike[str]) -> Tape:
        """Load the first session recorded in a JSONL ``trace`` hook file.

        Because child subagent runs may append to the same trace file as their
        parent, rows are filtered to match the ``session`` identifier of the
        first record.

        Args:
            path: Filesystem path to a JSONL file written by ``TraceHook``.

        Returns:
            ``Tape`` containing all recorded events for the first session.

        Raises:
            ValueError: If the trace file contains no complete JSONL events.
        """
        rows = read_jsonl(path)
        if not rows:
            raise ValueError(f"no events in {path}")
        # Filter by the first session id because subagents may share the same trace file.
        first = rows[0]["session"]
        return cls(
            Event(row["kind"], row["turn"], row["data"])
            for row in rows
            if row["session"] == first
        )

    def prefix(self, turn: int) -> Tape:
        """Return a new tape containing events up to the end of ``turn``.

        Turn ``0`` represents the initial pre-inference state (all events before
        the first ``BEFORE_SUMMARY`` or ``BEFORE_MODEL`` hook point).

        Args:
            turn: Target turn number to slice up to (``0`` for pre-model state,
                or a completed positive turn index).

        Returns:
            New ``Tape`` holding the prefix of events ending at ``turn``.

        Raises:
            ValueError: If ``turn`` is non-zero and no matching ``TURN_END``
                event exists in ``self.events``.
        """
        if turn == 0:
            events: list[Event] = []
            for event in self.events:
                # Stop before any model invocation (including context-summary calls).
                if event.kind in (HookPoint.BEFORE_SUMMARY, HookPoint.BEFORE_MODEL):
                    break
                events.append(event)
            return Tape(events)
        for index, event in enumerate(self.events):
            if event.kind == HookPoint.TURN_END and event.turn == turn:
                return Tape(self.events[: index + 1])
        raise ValueError(f"turn {turn} is not in the tape")

    def checkpoint(self) -> Checkpoint:
        """Reconstruct a ``Checkpoint`` from the last ``TURN_END`` event.

        Returns:
            ``Checkpoint`` decoded from the final ``TURN_END`` snapshot, or an
            empty default ``Checkpoint`` when no turn has completed.
        """
        ends = [e for e in self.events if e.kind == HookPoint.TURN_END]
        if not ends:
            return Checkpoint()
        last = ends[-1]
        return Checkpoint(
            tuple(Message.from_dict(data) for data in last.data["messages"]),
            last.turn,
            Usage(**last.data["usage"]),
            last.data["tool_calls"],
        )
