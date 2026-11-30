"""Abstract lifecycle contract for AgeRT session plugins.

This module defines ``Plugin``, the base class implemented by all feature
extensions (tools, memory, sandboxes, skills, MCP clients, etc.). A single
``Agent`` holds template ``Plugin`` instances; ``Session.__aenter__`` shallow-
copies each plugin before calling ``setup`` so concurrent sessions isolate their
per-run state, and guarantees ``close`` runs in reverse setup order.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agert.core.session.base import Session


class Plugin(ABC):
    """Abstract base class for plugins that attach capabilities to a session.

    Subclasses typically register tools via ``session.add_tool``, hooks via
    ``session.hooks.add``, system-prompt contributors via
    ``session.add_contributor``, or shared state via ``session.resources``
    during ``setup``, and release any acquired handles in ``close``.
    """

    @abstractmethod
    async def setup(self, session: Session) -> None:
        """Attach tools, hooks, contributors, and resources to a session.

        Called once per session on a shallow copy of the plugin inside
        ``Session.__aenter__`` before ``HookPoint.START`` is emitted.

        Args:
            session: Active ``Session`` instance being initialized.
        """

    async def close(self) -> None:
        """Release per-session resources acquired during ``setup``.

        Registered on the session's ``AsyncExitStack`` before ``setup`` runs so
        partial initialization failures still trigger cleanup in LIFO order.
        """
