"""Web interface application configuration.

Defines ``WebConfig`` for launching the HTTP/WebSocket web UI server and wiring it to
an ``AgentConfig`` equipped with the ``cli`` plugin.
"""

from __future__ import annotations

from dataclasses import dataclass

from agert.core.config import AgentConfig, Config


@dataclass(kw_only=True)
class WebConfig(Config):
    """Top-level configuration for the web UI server and its hosted agent.

    Attributes:
        type: Component identifier for the web interface (``"web"``).
        agent: Agent configuration whose plugins must include ``"cli"`` for
            permission handling and interactive command execution.
        host: Bind address for the HTTP server; anyone able to reach this host
            with the printed access URL inherits full agent capabilities over
            plain HTTP.
        port: TCP port to listen on; ``0`` lets the OS assign an ephemeral free
            port.
    """

    type: str = "web"
    # Agent plugins must include ``cli`` so the web UI can attach approval hooks.
    agent: AgentConfig
    # Bind address; clients with the printed link hold full agent access over plain HTTP.
    host: str = "127.0.0.1"
    # Listening port; 0 requests an OS-assigned free port.
    port: int = 8765
