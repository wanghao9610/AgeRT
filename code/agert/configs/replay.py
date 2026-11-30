"""Session replay plugin configuration.

Defines ``ReplayPluginConfig`` for restoring message history from a recorded
``trace`` hook JSONL file up to a specified turn before resuming execution.
"""

from __future__ import annotations

from dataclasses import dataclass

from agert.core.config import Config


@dataclass(kw_only=True)
class ReplayPluginConfig(Config):
    """Plugin configuration for resuming a previously traced session.

    Restores conversation state onto the main session only; external side
    effects such as sandboxes and other runtime resources are not recreated.

    Attributes:
        type: Registry key identifying the replay plugin (``"replay"``).
        path: Filesystem path to a JSONL file written by ``TraceHookConfig``;
            only the first recorded session in the file is loaded.
        turn: Turn index after which execution resumes; ``0`` restores the
            session state immediately before the first model call.
    """

    type: str = "replay"
    # JSONL trace file produced by the ``trace`` hook; reads only its first session.
    path: str
    # Turn index to resume after; 0 stops before the initial model call.
    turn: int
