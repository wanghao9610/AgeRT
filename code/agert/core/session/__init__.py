"""Per-run execution container and telemetry/result schemas.

This subpackage re-exports ``Session`` (the mutable runtime driver for one
agent run) alongside ``Event`` (traceable lifecycle/stream events) and
``RunResult`` (the final summary returned by ``Agent.run``).
"""

from .base import Session
from .schema import Event, RunResult

# Explicit public API surface exposed by ``agert.core.session``.
__all__ = ["Event", "RunResult", "Session"]
