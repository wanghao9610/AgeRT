"""Stateless agent assembly facade and immutable component specification.

This subpackage re-exports ``Agent`` (the high-level builder and execution
entry point) and ``Spec`` (the frozen dataclass holding resolved runtime
components without per-run state).
"""

from .base import Agent
from .schema import Spec

# Explicit public API surface exposed by ``agert.core.agent``.
__all__ = ["Agent", "Spec"]
