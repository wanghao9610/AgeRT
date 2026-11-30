"""Plugin that provisions a ``Sandbox`` in ``session.resources['sandbox']``."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from agert.core.plugin import Plugin
from agert.core.registry import PLUGINS, SANDBOXES

if TYPE_CHECKING:
    from agert.core.session.base import Session

    from .base import Sandbox


@PLUGINS.register("sandbox")
class SandboxPlugin(Plugin):
    """Plugin that builds, starts, exposes, and tears down a session sandbox.

    Registered under ``"sandbox"`` in ``PLUGINS``. Tools reading
    ``session.resources.get("sandbox")`` route shell and file operations through
    the provisioned instance.

    Attributes:
        config: Sandbox configuration dictionary or dataclass passed to
            ``SANDBOXES.build``.
        sandbox: Started ``Sandbox`` instance for this session, or ``None``
            before ``setup`` succeeds.
    """

    def __init__(self, sandbox: Any) -> None:
        """Store the sandbox configuration to instantiate per session.

        Args:
            sandbox: Configuration object or dict understood by ``SANDBOXES``.
        """
        self.config: Any = sandbox
        self.sandbox: Sandbox | None = None

    async def setup(self, session: Session) -> None:
        """Build and start the sandbox, registering it in ``session.resources``.

        Args:
            session: Active ``Session`` receiving ``resources["sandbox"]``.
        """
        self.sandbox = SANDBOXES.build(self.config)
        await self.sandbox.start()
        session.resources["sandbox"] = self.sandbox

    async def close(self) -> None:
        """Close the provisioned sandbox if ``setup`` created one."""
        if self.sandbox is not None:
            await self.sandbox.close()
