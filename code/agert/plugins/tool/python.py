"""Python code execution tool running snippets in an isolated subprocess.

Defines ``PythonTool`` (registered under ``TOOLS["python"]``), which runs
``python -c <code>`` either inside ``session.resources["sandbox"]`` or directly
on the host via ``run_process``.
"""

from __future__ import annotations

import math
import shlex
import sys
from typing import TYPE_CHECKING, Any

from agert.core.registry import TOOLS
from agert.plugins.sandbox.local import LocalSandbox
from agert.utils.process.execution import run_process
from agert.utils.serialization.schema import command_parameters

from .base import Tool
from .bash import command_result
from .schema import ToolResult

if TYPE_CHECKING:
    from agert.core.session.base import Session


@TOOLS.register("python")
class PythonTool(Tool):
    """Execute Python code in a fresh interpreter subprocess.

    Attributes:
        name: Registered tool name ``"python"``.
        description: Model-facing tool description.
        timeout: Default execution timeout in seconds when omitted by the call.
        max_chars: Per-stream output character cap for ``stdout`` and
            ``stderr``.
        executable: Optional explicit Python interpreter path/name; ``None``
            selects ``sys.executable`` locally or ``"python3"`` in remote
            sandboxes.
        parameters: JSON Schema generated from ``command_parameters``.
    """

    name: str = "python"
    description: str = "Run Python code in a new process and return its output."

    def __init__(
        self,
        timeout: float = 60.0,
        max_chars: int = 30000,
        executable: str | None = None,
    ) -> None:
        """Configure default timeout, output limits, and Python executable.

        Args:
            timeout: Default wall-clock limit in seconds per execution.
            max_chars: Maximum characters retained from each of ``stdout`` and
                ``stderr``.
            executable: Optional Python interpreter path or command name; when
                ``None``, uses ``sys.executable`` locally and ``"python3"`` in
                non-local sandboxes.
        """
        self.timeout: float = timeout
        self.max_chars: int = max_chars
        self.executable: str | None = executable
        self.parameters: dict[str, Any] = command_parameters("code", timeout)

    async def execute(self, args: dict[str, Any], session: Session) -> ToolResult:
        """Execute ``args["code"]`` in a new Python process and return output.

        Args:
            args: Tool arguments containing required ``"code"`` and optional
                ``"timeout"``.
            session: Active ``Session`` optionally holding a ``"sandbox"``
                resource.

        Returns:
            ``ToolResult`` formatted with stdout, stderr, and exit code, marked
            as an error when the exit code is non-zero.
        """
        # Treat missing or zero timeout overrides as requesting the tool default;
        # reject explicit negative timeouts instead of passing them to subprocesses.
        raw_timeout = args.get("timeout")
        if raw_timeout is not None:
            if (
                isinstance(raw_timeout, bool)
                or not isinstance(raw_timeout, (int, float))
                or not math.isfinite(raw_timeout)
                or raw_timeout < 0
            ):
                return ToolResult.of(
                    f"timeout must be a positive number, got {raw_timeout!r}", is_error=True
                )
        timeout = float(raw_timeout) if raw_timeout is not None and raw_timeout > 0 else self.timeout
        if timeout <= 0 or not math.isfinite(timeout):
            return ToolResult.of(f"timeout must be positive, got {timeout}", is_error=True)
        sandbox = session.resources.get("sandbox")
        # Host and LocalSandbox share the agent's Python environment, whereas
        # container sandboxes may not have sys.executable at the same path.
        default = (
            sys.executable
            if sandbox is None or isinstance(sandbox, LocalSandbox)
            else "python3"
        )
        argv = [self.executable or default, "-c", args["code"]]
        if sandbox is not None:
            # Quote argv into a single shell command for sandbox.run_limited.
            result = await sandbox.run_limited(shlex.join(argv), timeout, self.max_chars)
            stdout, stderr, code = result.stdout, result.stderr, result.code
        else:
            stdout, stderr, code = await run_process(
                argv, timeout=timeout, max_chars=self.max_chars
            )
        return command_result(stdout, stderr, code)
