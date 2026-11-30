"""Context strategies and compiled model-call views for ``agert.core.context``.

Re-exports the abstract ``Context`` base class, built-in context management
strategies (``FullContext``, ``WindowContext``, ``CompactContext``), and the
immutable ``ContextView`` snapshot passed to model adapters.
"""

from .base import Context
from .compact import CompactContext
from .full import FullContext
from .schema import ContextView
from .window import WindowContext

__all__ = [
    "CompactContext",
    "Context",
    "ContextView",
    "FullContext",
    "WindowContext",
]
