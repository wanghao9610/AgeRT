"""Session replay package for restoring and continuing recorded agent runs.

Re-exports the abstract ``Replay`` contract, ``Checkpoint`` snapshot schema,
``Tape`` JSONL trace loader, ``restore`` session-hydration helper, and
``ReplayPlugin`` session plugin.
"""

from __future__ import annotations

from .base import Replay
from .checkpoint import restore
from .plugin import ReplayPlugin
from .schema import Checkpoint
from .tape import Tape

__all__ = ["Checkpoint", "Replay", "ReplayPlugin", "Tape", "restore"]
