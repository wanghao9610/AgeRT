"""Plugin that restores a root session from a recorded trace at setup time."""

from __future__ import annotations

from typing import TYPE_CHECKING

from agert.core.plugin import Plugin
from agert.core.registry import PLUGINS
from agert.plugins.subagent import DEPTH

from .checkpoint import restore
from .tape import Tape

if TYPE_CHECKING:
    import os

    from agert.core.session.base import Session


@PLUGINS.register("replay")
class ReplayPlugin(Plugin):
    """Plugin that hydrates a session from a saved JSONL trace up to ``turn``.

    Registered under ``"replay"`` in ``PLUGINS``. Child subagent sessions (where
    ``DEPTH`` is set in ``session.resources``) are left empty rather than
    re-hydrating the parent's history.

    Attributes:
        path: Path to the JSONL trace file created by ``TraceHook``.
        turn: Turn number after which execution should resume.
    """

    def __init__(self, path: str | os.PathLike[str], turn: int) -> None:
        """Configure the replay source path and target turn boundary.

        Args:
            path: Filesystem path to the JSONL trace file.
            turn: Completed turn index to restore up to (``0`` restores state
                prior to the first model call).
        """
        self.path: str | os.PathLike[str] = path
        self.turn: int = turn

    async def setup(self, session: Session) -> None:
        """Restore the root session state from the configured trace file.

        Args:
            session: Active ``Session`` being initialized; nested subagent
                sessions carrying ``DEPTH`` in ``resources`` are skipped.
        """
        # Subagent sessions start with a clean state; only the root session is restored.
        if session.resources.get(DEPTH):
            return
        restore(session, Tape.load(self.path).prefix(self.turn))
