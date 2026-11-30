"""Data schemas and enumerations for CLI approvals, modes, and context charts.

Defines the immutable value objects and enums shared across ``agert.plugins.cli``
and interactive frontends (terminal CLI, web UI, and SDK ``Client``).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, StrEnum
from typing import Any

from agert.core.session.base import Session


class Mode(StrEnum):
    """Permission policy controlling which tool calls run without asking.

    Applies in addition to any tools explicitly listed in ``Permission.allow``.

    Attributes:
        ASK: Prompt for every tool call not explicitly allowed.
        EDITS: Auto-approve file-editing tools (``EDITS``) while asking for
            other unapproved tools.
        AUTO: Auto-approve all tool calls unless explicitly marked to ask.
    """

    ASK = "ask"
    # File edits.
    EDITS = "edits"
    # All of them.
    AUTO = "auto"


class Answer(Enum):
    """User decision returned for a pending tool-approval prompt.

    Attributes:
        YES: Approve this single tool invocation only.
        ALWAYS: Approve this tool invocation and remember the allowance for the
            remainder of the session.
        NO: Decline the tool invocation and cancel the active run.
    """

    YES = 0
    # Yes, and do not ask again in this session.
    ALWAYS = 1
    # No, and stop the run.
    NO = 2


@dataclass(frozen=True)
class Approval:
    """Payload describing a tool call awaiting user approval.

    Attributes:
        name: Registered name of the tool requesting execution.
        args: Parsed JSON argument mapping for the pending tool call.
        session: Active ``Session`` in which the tool call is executing, used
            by frontends to inspect tool metadata or preview file diffs.
    """

    name: str
    args: dict[str, Any]
    session: Session


@dataclass(frozen=True)
class Share:
    """Single named segment of a token-budget breakdown chart.

    Attributes:
        name: Human-readable label for the context category (for example
            ``"system prompt"``, ``"tools"``, or ``"user"``).
        tokens: Estimated token count attributed to this category.
    """

    name: str
    # Estimated.
    tokens: int
