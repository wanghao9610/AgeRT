"""Configuration schema for an external Model Context Protocol (MCP) server."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MCPServer:
    """Connection specification for a server reached over stdio or streamable HTTP.

    When ``url`` is non-empty, ``MCPClient`` connects via streamable HTTP
    (optionally attaching ``headers``); otherwise it spawns a local subprocess
    using ``command`` and ``args``.

    Attributes:
        name: Logical server identifier used as the prefix in exposed tool names
            (``"<name>__<tool>"``).
        command: Executable launched for stdio transport when ``url`` is empty.
        args: Positional command-line arguments passed to ``command``.
        env: Optional environment mapping overriding the subprocess environment.
        cwd: Optional working directory for the stdio subprocess.
        encoding: Character encoding used to decode/encode stdio streams.
        encoding_errors: Error handler for undecodable stdio bytes (``"strict"``,
            ``"ignore"``, or ``"replace"``).
        url: Endpoint URL for streamable HTTP transport.
        headers: Optional HTTP headers sent with every streamable HTTP request.
        timeout: Read timeout in seconds; ``None`` defers to the MCP library
            default.
    """

    name: str
    command: str = ""
    args: tuple[str, ...] = ()
    env: dict[str, str] | None = None
    cwd: str | None = None
    # Encoding of the stdio streams and error handling mode ("strict", "ignore",
    # or "replace") for bytes that cannot be decoded.
    encoding: str = "utf-8"
    encoding_errors: str = "strict"
    url: str = ""
    # Headers attached to every outgoing streamable HTTP request.
    headers: dict[str, str] | None = None
    # Seconds to wait for a reply; None leaves the MCP library default intact.
    timeout: float | None = None

    def __post_init__(self) -> None:
        """Freeze ``args`` as a tuple when constructed from a mapping."""
        if not isinstance(self.args, tuple):
            object.__setattr__(self, "args", tuple(self.args))
