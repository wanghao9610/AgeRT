"""Asynchronous subprocess execution with timeouts and output truncation.

This module provides ``run_process`` and ``clip_output`` for running external
commands safely in ``asyncio`` applications (such as shell/Python tools and
local or Docker sandboxes). It depends solely on the Python standard library
and assumes a POSIX environment supporting ``start_new_session=True`` and
``os.killpg`` for process-group cleanup.
"""

from __future__ import annotations

import asyncio
import codecs
from collections.abc import Awaitable, Callable, Mapping, Sequence
import operator
import os
import signal
from typing import Any

from .output import _truncated, clip_output as clip_output


async def run_process(
    argv: Sequence[str | os.PathLike[str]],
    *,
    timeout: float | None = None,
    cwd: str | os.PathLike[str] | None = None,
    env: Mapping[str, str] | None = None,
    stdin: bytes | None = None,
    max_chars: int | None = None,
    on_stop_failure: Callable[[], Awaitable[Any]] | None = None,
) -> tuple[str, str, int | None]:
    """Run ``argv`` in an isolated process group and return decoded streams and code.

    ``max_chars`` limits each output stream independently and appends a notice
    reporting how many characters were omitted. A timeout or cancellation stops
    the process group, and a timeout returns exit code ``124`` (matching GNU
    ``timeout``). When ``on_stop_failure`` is provided, ``stdin`` remains open
    after writing initial input; on interruption, ``stdin`` is closed first to
    signal graceful shutdown, and ``on_stop_failure`` is awaited if the process
    does not finish within 5 seconds.

    Args:
        argv: Executable and argument sequence passed to
            ``asyncio.create_subprocess_exec``.
        timeout: Maximum wall-clock seconds to wait before aborting the run, or
            ``None`` to wait indefinitely.
        cwd: Working directory for the child process, or ``None`` to inherit.
        env: Extra environment variables merged on top of ``os.environ``, or
            ``None`` to inherit the current environment unchanged.
        stdin: Optional raw bytes written to the child's standard input.
        max_chars: Per-stream character cap applied while decoding ``stdout``
            and ``stderr``, or ``None`` for unbounded output.
        on_stop_failure: Optional async fallback invoked when graceful shutdown
            via closing ``stdin`` times out during cancellation or timeout.

    Returns:
        Three-tuple of ``(stdout, stderr, returncode)``. On timeout, returns
        ``("", f"timed out after {timeout}s", 124)``.
    """
    if max_chars is not None:
        max_chars = max(0, operator.index(max_chars))

    # Start the child in a new session/process group so teardown can signal the
    # entire process tree rather than only the direct child PID.
    process = await asyncio.create_subprocess_exec(
        *argv,
        cwd=cwd,
        env={**os.environ, **env} if env else None,
        stdin=(
            asyncio.subprocess.PIPE
            if stdin is not None or on_stop_failure is not None
            else asyncio.subprocess.DEVNULL
        ),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        start_new_session=True,
    )
    output = asyncio.create_task(_collect(process, stdin, max_chars, on_stop_failure is not None))
    try:
        async with asyncio.timeout(timeout):
            # Shield output collection so timeout/cancellation runs _stop cleanly
            # before cancelling the reader task.
            out, err = await asyncio.shield(output)
    except BaseException as error:
        cleanup = asyncio.create_task(_stop(process, output, on_stop_failure))
        interrupted = False
        # Shield cleanup against repeated cancellations so the child process
        # group is never left orphaned if the caller cancels again mid-teardown.
        while not cleanup.done():
            try:
                await asyncio.shield(cleanup)
            except asyncio.CancelledError:
                interrupted = True
        cleanup.result()
        if interrupted:
            raise asyncio.CancelledError
        if isinstance(error, TimeoutError):
            return "", f"timed out after {timeout}s", 124
        raise
    return out, err, process.returncode


async def _collect(
    process: asyncio.subprocess.Process,
    stdin: bytes | None,
    max_chars: int | None,
    keep_stdin_open: bool,
) -> tuple[str, str]:
    """Stream stdin and concurrently drain stdout/stderr until the process exits.

    Args:
        process: Running subprocess handle with piped ``stdout`` and ``stderr``.
        stdin: Optional bytes to write to ``process.stdin``.
        max_chars: Per-stream character limit, or ``None`` for unlimited reads.
        keep_stdin_open: Whether to leave ``process.stdin`` open after writing
            initial input so closing it later can signal graceful shutdown.

    Returns:
        Pair of decoded ``(stdout, stderr)`` strings.
    """

    async def send_input() -> None:
        """Write ``stdin`` bytes to the child pipe and close it unless kept open."""
        pipe = process.stdin
        if pipe is None or pipe.is_closing():
            return
        try:
            if stdin:
                pipe.write(stdin)
                await pipe.drain()
        except (BrokenPipeError, ConnectionResetError):
            # The child may exit before consuming all input; stream reads still proceed.
            pass
        finally:
            if not keep_stdin_open:
                pipe.close()

    # Read both output streams and write stdin concurrently to avoid pipe deadlocks.
    out, err, _ = await asyncio.gather(
        _read_output(process.stdout, max_chars),
        _read_output(process.stderr, max_chars),
        send_input(),
    )
    await process.wait()
    if process.stdin is not None:
        process.stdin.close()
    return out, err


async def _read_output(reader: asyncio.StreamReader, max_chars: int | None) -> str:
    """Drain an output stream and decode it as UTF-8, optionally capping length.

    When ``max_chars`` is set, decoding uses an incremental UTF-8 decoder so
    multi-byte code points split across chunk boundaries are decoded intact,
    and the reader still drains to EOF so the child never blocks on a full pipe
    and the omitted character count is exact.

    Args:
        reader: Subprocess stream reader for ``stdout`` or ``stderr``.
        max_chars: Maximum number of characters to retain, or ``None`` for all.

    Returns:
        Decoded stream text, with a truncation footer if ``max_chars`` was
        exceeded.
    """
    if max_chars is None:
        return (await reader.read()).decode(errors="replace")
    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    parts: list[str] = []
    kept, omitted = 0, 0
    while True:
        chunk = await reader.read(65536)
        decoded = decoder.decode(chunk, final=not chunk)
        remaining = max_chars - kept
        part = decoded[:remaining]
        if part:
            parts.append(part)
            kept += len(part)
        omitted += len(decoded) - len(part)
        if not chunk:
            return _truncated("".join(parts), omitted)


async def _stop(
    process: asyncio.subprocess.Process,
    output: asyncio.Task[tuple[str, str]],
    on_stop_failure: Callable[[], Awaitable[Any]] | None,
) -> None:
    """Stop a timed-out or cancelled subprocess and drain its collector task.

    When ``on_stop_failure`` is provided, closing ``stdin`` first gives
    cooperative wrappers (such as Docker exec scripts) up to 5 seconds to
    clean up remotely before falling back to ``on_stop_failure`` and killing
    the local process group.

    Args:
        process: Running subprocess handle.
        output: Background ``_collect`` task reading the process streams.
        on_stop_failure: Optional async fallback called if graceful ``stdin``
            shutdown does not finish within 5 seconds.
    """
    try:
        if on_stop_failure is not None:
            process.stdin.close()
            try:
                async with asyncio.timeout(5):
                    await asyncio.shield(output)
                return
            except TimeoutError:
                await on_stop_failure()
    finally:
        if process.returncode is None or not output.done():
            await _kill(process)
            output.cancel()
            await asyncio.gather(output, return_exceptions=True)


async def _kill(process: asyncio.subprocess.Process) -> None:
    """Force-kill the subprocess's entire process group and wait for exit.

    Args:
        process: Subprocess launched with ``start_new_session=True``.
    """
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        # Process group already exited before SIGKILL was delivered.
        pass
    await process.wait()
