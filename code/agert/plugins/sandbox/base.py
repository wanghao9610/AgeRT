"""Abstract contract for isolated command execution and file I/O sandboxes."""

from __future__ import annotations

from abc import ABC, abstractmethod

from agert.utils.process.output import clip_output

from .schema import CommandResult


class Sandbox(ABC):
    """Abstract execution environment backing file and shell tools.

    Implementations manage environment lifecycle (``start``/``close``), execute
    shell commands with timeouts and optional output limits, and expose binary
    file read/write primitives scoped to the sandbox.
    """

    @abstractmethod
    async def start(self) -> None:
        """Initialize or start the underlying sandbox environment."""

    @abstractmethod
    async def close(self) -> None:
        """Tear down the sandbox and release all associated resources."""

    @abstractmethod
    async def run(self, command: str, timeout: float) -> CommandResult:
        """Execute a shell command inside the sandbox.

        Args:
            command: Shell command string executed via ``bash``.
            timeout: Maximum execution time in seconds; exit code ``124``
                indicates that the command timed out.

        Returns:
            ``CommandResult`` containing captured streams and exit code.
        """

    async def run_limited(
        self, command: str, timeout: float, max_chars: int | None
    ) -> CommandResult:
        """Execute a shell command with per-stream output truncation.

        Subclasses can override this to cap output incrementally while reading
        process streams rather than truncating after completion.

        Args:
            command: Shell command string executed via ``bash``.
            timeout: Maximum execution time in seconds.
            max_chars: Maximum characters retained per stream, or ``None`` for
                unbounded output.

        Returns:
            ``CommandResult`` with ``stdout`` and ``stderr`` clipped to
            ``max_chars``.
        """
        result = await self.run(command, timeout)
        return CommandResult(
            clip_output(result.stdout, max_chars),
            clip_output(result.stderr, max_chars),
            result.code,
        )

    @abstractmethod
    async def read(self, path: str) -> bytes:
        """Read raw bytes from ``path`` inside the sandbox.

        Args:
            path: Relative or sandbox-scoped path to read.

        Returns:
            Raw file contents as ``bytes``.
        """

    @abstractmethod
    async def write(self, path: str, data: bytes) -> None:
        """Write raw bytes to ``path`` inside the sandbox.

        Args:
            path: Destination path inside the sandbox; missing parent
                directories are created when supported.
            data: Raw byte payload to write.
        """
