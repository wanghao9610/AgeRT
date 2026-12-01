"""Shared runtime data models and constants for interactive AgeRT interfaces.

Defines the ``SHELL`` prefix constant, immutable ``Change`` and ``Pending``
interaction payloads, and the mutable ``Live`` state container updated while
an agent turn is streaming or executing tools.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

from agert.core.message import ToolCallBlock

# Leading input character that dispatches a user-initiated shell command.
SHELL: str = "!"


@dataclass(frozen=True)
class Change:
    """Before-and-after text snapshot for a pending or completed file edit.

    Attributes:
        before: Original file contents prior to applying the edit (empty for
            newly created files).
        after: Resulting file contents after applying the edit.
    """

    before: str
    after: str


@dataclass(frozen=True, kw_only=True)
class Pending:
    """Interactive prompt awaiting a user choice or tool-approval decision.

    Subclasses in ``agert.app.cli`` and ``agert.app.web`` attach frontend-
    specific rendering fields on top of this shared resolution contract.

    Attributes:
        question: Prompt question displayed above the selectable options.
        options: Ordered tuple of choice labels presented to the user.
        escape: Fallback value resolved into ``answer`` if the user dismisses
            or escapes the prompt, or ``None`` when dismissal leaves no index.
        answer: Future resolved with the zero-based selected option index or
            ``escape`` once the user responds.
    """

    question: str = ""
    options: tuple[str, ...]
    # Fallback answer resolved when the user dismisses the prompt.
    escape: int | None = None
    # Resolves to the chosen option index or ``escape``.
    answer: asyncio.Future[int | None] = field(
        default_factory=lambda: asyncio.get_running_loop().create_future()
    )


@dataclass
class Live:
    """Mutable progress snapshot for the currently executing interface task.

    Updated incrementally by ``Interface`` callbacks as the model thinks,
    streams reply text, and invokes tools or nested subagents.

    Attributes:
        started: Monotonic timestamp when the tracked run began.
        phase: Human-readable status label (such as ``"Thinking"``,
            ``"Writing"``, ``"Running"``, or ``"Waiting for you"``).
        called: Monotonic timestamp when the current model request started.
        first: Monotonic timestamp when the first visible text delta arrived
            for the current model call, or ``None`` prior to text output.
        thought: Accumulated reasoning text for the live thinking preview.
        text: Unflushed streamed reply text not yet emitted as finished blocks.
        spilled: Whether earlier completed Markdown blocks of the current
            reply have already been flushed to the transcript.
        call: Active main-session ``ToolCallBlock`` currently running, or
            ``None`` between tool calls.
        change: File diff preview associated with ``call``, or ``None`` when
            the tool is not a plain file edit.
        children: Sequence of ``(tool_name, args)`` pairs recorded for tool
            calls made by nested subagents while ``call`` is running.
    """

    started: float = field(default_factory=time.monotonic)
    phase: str = "Thinking"
    # Timestamps tracking the active model call and its first visible text.
    called: float = 0.0
    first: float | None = None
    # Accumulated reasoning trace shown in the live preview area.
    thought: str = ""
    # Buffered reply text not yet flushed, and whether prior blocks spilled.
    text: str = ""
    spilled: bool = False
    # Active main tool call, optional file diff, and nested subagent tool calls.
    call: ToolCallBlock | None = None
    change: Change | None = None
    children: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
