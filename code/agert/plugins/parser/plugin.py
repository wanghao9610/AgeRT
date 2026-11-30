"""Session plugin registering a plain-text tool-call ``Parser`` hook."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from agert.core.plugin import Plugin
from agert.core.registry import PARSERS, PLUGINS

if TYPE_CHECKING:
    from agert.core.session.base import Session


@PLUGINS.register("parser")
class ParserPlugin(Plugin):
    """Plugin that instantiates a configured ``Parser`` and attaches it as a hook.

    Attributes:
        config: Parser configuration passed to ``PARSERS.build``.
    """

    def __init__(self, parser: Any) -> None:
        """Configure the plugin with a parser specification.

        Args:
            parser: Configuration dictionary or dataclass resolved through
                ``PARSERS.build``.
        """
        self.config: Any = parser

    async def setup(self, session: Session) -> None:
        """Build the configured ``Parser`` and register it on ``session.hooks``.

        Args:
            session: Active ``Session`` whose model calls and responses will be
                adapted by the parser hook.
        """
        session.hooks.add(PARSERS.build(self.config))
