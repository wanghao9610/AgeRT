"""Interactive terminal CLI front-end package for AgeRT.

Re-exports the ``CLI`` application class, which binds ``agert.app.base.Interface``
to a ``prompt_toolkit`` and ``rich`` terminal screen for conversational agent
sessions.
"""

from .app import CLI

# Public package export for ``from agert.app.cli import CLI``.
__all__ = ["CLI"]
