"""Immutable run events, final run results, and JSON-safe payload encoding.

This module defines ``Event`` (used for tracing hooks, replay tapes, and SDK
event streams), ``RunResult`` (the aggregate outcome of an ``Agent.run`` call),
and the recursive ``_encode`` helper that converts runtime objects into plain
JSON-serializable primitives.
"""

from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass
from typing import Any

from agert.core.message import Block, Message
from agert.core.message.block import to_dict
from agert.core.model.schema import ModelRequest, Usage


@dataclass(frozen=True)
class Event:
    """Immutable telemetry record emitted during a session run.

    Attributes:
        kind: Event identifier string (such as a ``HookPoint`` or
            ``EventKind`` value).
        turn: Zero-based or current turn counter at the moment the event was
            recorded.
        data: Arbitrary event payload; serialized recursively by ``to_dict``.
    """

    kind: str
    turn: int
    data: Any = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize this event into a JSON-compatible dictionary.

        Returns:
            Dictionary with ``"kind"`` coerced to ``str``, ``"turn"``, and
            recursively encoded ``"data"``.
        """
        return {"kind": str(self.kind), "turn": self.turn, "data": _encode(self.data)}


@dataclass(frozen=True)
class RunResult:
    """Final outcome summary returned after an agent run completes or stops.

    Attributes:
        message: Final assistant ``Message`` produced by the run, or ``None`` if
            no assistant reply was generated.
        messages: Complete immutable tuple of ``Message`` objects recorded in
            the session transcript.
        usage: Cumulative token ``Usage`` across all model calls in the run.
        turns: Total number of completed turns in the session.
        stop: Reason string supplied by a ``Stop`` hook signal, or empty string
            when the loop terminated naturally.
    """

    message: Message | None
    messages: tuple[Message, ...]
    usage: Usage
    turns: int
    # Reason given by ``Stop``; empty when the loop finished naturally.
    stop: str


def _encode(value: Any) -> Any:
    """Recursively convert runtime objects into JSON-serializable structures.

    ``Message``, ``Block``, and ``ModelRequest`` are themselves dataclasses, so
    they are matched before the generic ``is_dataclass`` branch to preserve
    custom block serialization and drop non-serializable streaming callbacks.

    Args:
        value: Arbitrary event payload value to encode.

    Returns:
        Plain dicts, lists, or primitive values suitable for JSON output.
    """
    if isinstance(value, Message):
        return value.to_dict()
    if isinstance(value, Block):
        return to_dict(value)
    if isinstance(value, BaseException):
        return {"type": type(value).__name__, "message": str(value)}
    if isinstance(value, ModelRequest):
        # Omit on_delta/on_think_delta callbacks, which are not serializable.
        return {
            "system": value.system,
            "messages": _encode(value.messages),
            "tools": _encode(value.tools),
        }
    if is_dataclass(value) and not isinstance(value, type):
        return {f.name: _encode(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, (list, tuple)):
        return [_encode(item) for item in value]
    if isinstance(value, dict):
        return {key: _encode(item) for key, item in value.items()}
    return value
