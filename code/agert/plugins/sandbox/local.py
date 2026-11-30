"""Local filesystem and subprocess implementation of ``Sandbox``."""

from __future__ import annotations

import asyncio
import math
from pathlib import Path
import stat
from typing import TYPE_CHECKING

from agert.core.registry import SANDBOXES
from agert.utils.process.execution import run_process

from .base import Sandbox
from .schema import CommandResult

if TYPE_CHECKING:
    from collections.abc import Mapping
    import os


@SANDBOXES.register("local")
class LocalSandbox(Sandbox):
    """Sandbox running shell commands and file operations on the local host.

    Registered under ``"local"`` in ``SANDBOXES``. File operations (``read`` and
    ``write``) are confined within ``root``, whereas shell commands execute as
    local subprocesses starting in ``root``.

    Attributes:
        root: Resolved working directory path acting as the sandbox root.
        env: Optional extra environment variables merged into subprocess runs.
    """

    def __init__(
        self,
        workdir: str | os.PathLike[str],
        env: Mapping[str, str] | None = None,
    ) -> None:
        """Initialize a local sandbox rooted at ``workdir``.

        Args:
            workdir: Directory path used as the working directory and file root.
            env: Optional environment variable overrides merged on top of the
                host environment for executed commands.
        """
        self.root: Path = Path(workdir).resolve()
        self.env: Mapping[str, str] | None = env

    async def start(self) -> None:
        """Ensure the local working directory exists."""
        self.root.mkdir(parents=True, exist_ok=True)

    async def close(self) -> None:
        """Perform no-op teardown for the local host sandbox."""
        pass

    async def run(
        self,
        command: str,
        timeout: float,
        *,
        max_chars: int | None = None,
    ) -> CommandResult:
        """Run a ``bash -c`` command in ``self.root`` with timeout and capping.

        Args:
            command: Shell command string passed to ``bash -c``.
            timeout: Maximum execution time in seconds.
            max_chars: Optional per-stream output character cap applied during
                stream decoding.

        Returns:
            ``CommandResult`` containing decoded streams and process exit code.
        """
        if timeout <= 0 or not math.isfinite(timeout):
            return CommandResult("", f"timed out after {timeout}s", 124)
        return CommandResult(
            *await run_process(
                ["bash", "-c", command],
                timeout=timeout,
                cwd=self.root,
                env=self.env,
                max_chars=max_chars,
            )
        )

    async def run_limited(
        self, command: str, timeout: float, max_chars: int | None
    ) -> CommandResult:
        """Run a shell command with streaming output truncation at ``max_chars``.

        Args:
            command: Shell command string passed to ``bash -c``.
            timeout: Maximum execution time in seconds.
            max_chars: Maximum characters retained per output stream, or
                ``None`` for unbounded output.

        Returns:
            ``CommandResult`` with streams capped during reading.
        """
        return await self.run(command, timeout, max_chars=max_chars)

    async def read(self, path: str) -> bytes:
        """Read raw bytes from ``path`` resolved safely inside ``self.root``.

        Args:
            path: Path relative to ``self.root``.

        Returns:
            File contents as raw ``bytes``.

        Raises:
            ValueError: If ``path`` resolves outside ``self.root``.
        """
        target = self._resolve(path)

        def read_regular() -> bytes:
            """Verify ``target`` is a regular file before reading bytes."""
            mode = target.stat().st_mode
            if stat.S_ISDIR(mode):
                raise IsADirectoryError(f"path is a directory: {path}")
            if not stat.S_ISREG(mode):
                raise ValueError(f"not a regular file: {path}")
            return target.read_bytes()

        return await asyncio.to_thread(read_regular)

    async def write(self, path: str, data: bytes) -> None:
        """Write raw bytes to ``path`` inside ``self.root``, creating parents.

        Args:
            path: Destination path relative to ``self.root``.
            data: Raw byte payload to persist.

        Raises:
            ValueError: If ``path`` resolves outside ``self.root``.
        """
        target = self._resolve(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(target.write_bytes, data)

    def _resolve(self, path: str) -> Path:
        """Resolve ``path`` under ``self.root`` and reject directory escapes.

        Args:
            path: Candidate relative or absolute path string.

        Returns:
            Resolved ``Path`` guaranteed to sit inside ``self.root``.

        Raises:
            ValueError: If symlink/parent resolution places the target outside
                ``self.root``.
        """
        target = (self.root / path).resolve()
        if not target.is_relative_to(self.root):
            raise ValueError(f"path is outside the sandbox: {path}")
        return target
