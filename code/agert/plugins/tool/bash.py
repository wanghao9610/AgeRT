"""Shell command execution tool and shared command-tool helpers.

Defines ``BashTool`` (registered under ``TOOLS["bash"]``) and the
``command_result`` formatter shared with ``PythonTool``. The command schema
builder lives in ``utils.serialization.schema`` and is re-exported here.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

from agert.core.registry import TOOLS
from agert.utils.process.execution import run_process
from agert.utils.process.output import clip_output
from agert.utils.serialization.schema import command_parameters as command_parameters

from .base import Tool
from .schema import ToolResult

if TYPE_CHECKING:
    from agert.core.session.base import Session


@TOOLS.register("bash")
class BashTool(Tool):
    """Execute a bash command in the session sandbox or directly on the host.

    Attributes:
        name: Registered tool name ``"bash"``.
        description: Model-facing tool description.
        timeout: Default execution timeout in seconds when omitted by the call.
        max_chars: Per-stream output character cap for ``stdout`` and
            ``stderr``.
        parameters: JSON Schema generated from ``command_parameters``.
    """

    name: str = "bash"
    description: str = "Run a bash command and return its stdout, stderr and exit code."

    def __init__(self, timeout: float = 60.0, max_chars: int = 30000) -> None:
        """Configure default timeout and output truncation limits.

        Args:
            timeout: Default wall-clock limit in seconds per command.
            max_chars: Maximum characters retained from each of ``stdout`` and
                ``stderr``.
        """
        self.timeout: float = timeout
        self.max_chars: int = max_chars
        self.parameters: dict[str, Any] = command_parameters("command", timeout)

    async def execute(self, args: dict[str, Any], session: Session) -> ToolResult:
        """Run ``args["command"]`` in ``bash`` and format streams and exit code.

        Routes execution through ``session.resources["sandbox"]`` when a
        sandbox plugin is attached, otherwise runs directly via ``run_process``.

        Args:
            args: Tool arguments containing required ``"command"`` and optional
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
        if sandbox is not None:
            result = await sandbox.run_limited(args["command"], timeout, self.max_chars)
            stdout, stderr, code = result.stdout, result.stderr, result.code
        else:
            stdout, stderr, code = await run_process(
                ["bash", "-c", args["command"]], timeout=timeout, max_chars=self.max_chars
            )
        return command_result(stdout, stderr, code)


def command_result(
    stdout: str, stderr: str, code: int | None, max_chars: int | None = None
) -> ToolResult:
    """Format command streams and exit code into a ``ToolResult``.

    Args:
        stdout: Captured standard output text.
        stderr: Captured standard error text.
        code: Process exit status code, or ``None`` if unavailable.
        max_chars: Optional per-stream character cap applied via ``clip_output``.

    Returns:
        ``ToolResult`` containing formatted streams and exit code, with
        ``is_error=True`` whenever ``code != 0``.
    """
    stdout, stderr = clip_output(stdout, max_chars), clip_output(stderr, max_chars)
    text = f"stdout:\n{stdout}\nstderr:\n{stderr}\nexit code: {code}"
    return ToolResult.of(text, is_error=code != 0)
