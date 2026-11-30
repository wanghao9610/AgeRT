"""Python SDK package for running and streaming AgeRT agents programmatically.

Re-exports ``Client`` and ``Run`` for multi-turn sessions, ``run`` and
``stream`` for single-shot convenience calls, ``Attachment`` for in-memory file
payloads, ``load_config`` for reading JSON configurations, and ``EventKind``
and ``RunError`` for event/error handling.
"""

from __future__ import annotations

from agert.plugins.media.schema import Attachment

from .client import Client, Run, load_config, run, stream
from .schema import EventKind, RunError

__all__ = ["Attachment", "Client", "EventKind", "Run", "RunError", "load_config", "run", "stream"]
