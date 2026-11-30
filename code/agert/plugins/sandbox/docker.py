"""Docker-backed ``Sandbox`` executing commands and file I/O via the CLI."""

from __future__ import annotations

import asyncio
import base64
import math
import shlex
from typing import TYPE_CHECKING
from uuid import uuid4

from agert.core.registry import SANDBOXES
from agert.utils.process.execution import run_process

from .base import Sandbox
from .schema import CommandResult

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping


# Docker keeps this wrapper shell's stdin open until the host asks it to stop.
# Bash job control gives the timed command its own process group before the
# stdin watcher starts, enabling reliable group-wide SIGKILL on cancellation.
_RUN: str = r"""
IFS= read -r start && [[ $start == start ]] || exit 125
trap 'stopping=1' USR1
trap 'timed_out=1; stopping=1' USR2
set -m
timeout -k 1s -- "$1" bash -c "$2" </dev/null &
job=$!
{ sleep "$1" </dev/null >/dev/null 2>&1 && kill -USR2 "$$" 2>/dev/null; } </dev/null >/dev/null 2>&1 &
timer=$!
set +m
{ IFS= read -r; kill -USR1 "$$"; } <&0 >/dev/null 2>&1 &
watcher=$!
wait "$job" 2>/dev/null
code=$?
out_fd=$(readlink /proc/$$/fd/1 2>/dev/null || true)
err_fd=$(readlink /proc/$$/fd/2 2>/dev/null || true)
has_pipe_holder() {
    local stat row state ppid group rest pid fd link
    for stat in /proc/[0-9]*/stat; do
        { IFS= read -r row <"$stat"; } 2>/dev/null || continue
        read -r state ppid group rest <<< "${row##*) }"
        if [[ $group == "$job" && $state != Z && $state != X ]]; then
            pid=${stat#/proc/}
            pid=${pid%/stat}
            for fd in "/proc/$pid/fd/"*; do
                link=$(readlink "$fd" 2>/dev/null || true)
                if [[ -n $link && ( $link == "$out_fd" || $link == "$err_fd" ) ]]; then
                    return 0
                fi
            done
        fi
    done
    return 1
}
while [[ ! $stopping ]] && has_pipe_holder; do
    sleep 0.05
done
kill -KILL -- "-$timer" "$watcher" 2>/dev/null
wait "$timer" "$watcher" 2>/dev/null
if [[ $stopping ]]; then
    kill -KILL -- "-$job" 2>/dev/null
    wait "$job" 2>/dev/null
    # Zombies can remain until PID 1 reaps them. Only wait for live members.
    while :; do
        active=
        for stat in /proc/[0-9]*/stat; do
            { IFS= read -r row <"$stat"; } 2>/dev/null || continue
            read -r state ppid group rest <<< "${row##*) }"
            if [[ $group == "$job" && $state != Z && $state != X ]]; then
                active=1
                break
            fi
        done
        [[ $active ]] || break
        sleep 0.02
    done
    if [[ $timed_out ]]; then
        exit 124
    fi
    exit 125
fi
exit "$code"
"""


@SANDBOXES.register("docker")
class DockerSandbox(Sandbox):
    """Sandbox backed by a per-session Docker container managed via CLI.

    Registered under ``"docker"`` in ``SANDBOXES``. Arguments that are ``None``
    or empty defer to Docker defaults; ``run_args`` passes through arbitrary
    extra ``docker run`` flags.

    Attributes:
        image: Docker image name or reference used to create the container.
        workdir: Default working directory inside the container.
        docker: Path or executable name of the Docker CLI client.
        name: Unique generated container name for this sandbox instance.
        run_args: Assembled CLI flags passed to ``docker run``.
    """

    def __init__(
        self,
        image: str,
        workdir: str = "/workspace",
        *,
        docker: str = "docker",
        # Resources.
        cpus: float | None = None,
        memory: str | None = None,
        shm_size: str | None = None,
        pids_limit: int | None = None,
        gpus: str | None = None,
        # Isolation.
        network: str | None = None,
        user: str | None = None,
        read_only: bool = False,
        # Image and contents.
        platform: str | None = None,
        pull: str | None = None,
        env: Mapping[str, str] | None = None,
        volumes: Iterable[str] = (),
        run_args: Iterable[str] = (),
    ) -> None:
        """Configure the container specification and assemble ``docker run`` flags.

        Args:
            image: Container image reference (must provide ``bash``, ``timeout``,
                and ``base64``).
            workdir: Container working directory set via ``-w``.
            docker: Docker CLI executable name or path.
            cpus: Optional CPU quota passed to ``--cpus``.
            memory: Optional memory limit string passed to ``--memory``.
            shm_size: Optional ``/dev/shm`` size passed to ``--shm-size``.
            pids_limit: Optional maximum process count passed to ``--pids-limit``.
            gpus: Optional GPU selector passed to ``--gpus``.
            network: Optional Docker network mode passed to ``--network``.
            user: Optional container user spec passed to ``--user``.
            read_only: Whether to mount the container root filesystem read-only.
            platform: Optional target platform passed to ``--platform``.
            pull: Optional image pull policy passed to ``--pull``.
            env: Optional mapping of environment variables injected via ``--env``.
            volumes: Iterable of bind-mount specs passed via ``--volume``.
            run_args: Additional raw CLI flags appended to ``docker run``.
        """
        self.image: str = image
        self.workdir: str = workdir
        self.docker: str = docker
        self.name: str = f"agert-{uuid4().hex}"
        flags: dict[str, float | int | str | None] = {
            "cpus": cpus,
            "memory": memory,
            "shm-size": shm_size,
            "pids-limit": pids_limit,
            "gpus": gpus,
            "network": network,
            "user": user,
            "platform": platform,
            "pull": pull,
        }
        self.run_args: list[str] = [
            f"--{name}={value}" for name, value in flags.items() if value is not None
        ]
        if read_only:
            self.run_args.append("--read-only")
        self.run_args += [f"--env={name}={value}" for name, value in (env or {}).items()]
        self.run_args += [f"--volume={volume}" for volume in volumes]
        self.run_args += run_args

    async def start(self) -> None:
        """Start the detached container running ``sleep infinity``.

        Raises:
            RuntimeError: If ``docker run`` exits with a non-zero status code.
        """
        args = ["run", "-d", "--name", self.name, "-w", self.workdir, *self.run_args]
        _, stderr, code = await run_process(
            [self.docker, *args, self.image, "sleep", "infinity"]
        )
        if code:
            raise RuntimeError(f"docker run failed: {stderr.strip()}")

    async def close(self) -> None:
        """Force-remove the container, ignoring missing-container errors.

        Raises:
            RuntimeError: If ``docker rm -f`` fails for a reason other than an
                already-absent container.
        """
        # The container may not exist if start() failed before container creation.
        _, stderr, code = await run_process([self.docker, "rm", "-f", self.name], timeout=15)
        if code and "No such container" not in stderr:
            raise RuntimeError(f"docker rm failed: {stderr.strip()}")

    async def run(
        self,
        command: str,
        timeout: float,
        *,
        max_chars: int | None = None,
    ) -> CommandResult:
        """Execute ``command`` inside the running container via ``docker exec``.

        Uses ``_RUN`` with an open stdin handshake so host-side timeout or
        cancellation can close stdin to kill the container-side process group
        before escalating to container restart.

        Args:
            command: Shell command string evaluated inside the container.
            timeout: Command timeout in seconds; the outer ``docker exec``
                process waits an extra 5 seconds for container-side cleanup.
            max_chars: Optional per-stream output character cap applied during
                stream decoding.

        Returns:
            ``CommandResult`` containing decoded streams and exit code.
        """
        if timeout <= 0 or not math.isfinite(timeout):
            return CommandResult("", f"timed out after {timeout}s", 124)
        argv = ["bash", "-c", _RUN, "agert-exec", f"{timeout}s", command]
        stdout, stderr, code = await run_process(
            [self.docker, "exec", "-i", "-w", self.workdir, self.name, *argv],
            # Give in-container timeout + _RUN teardown a 5s grace window.
            timeout=timeout + 5,
            stdin=b"start\n",
            max_chars=max_chars,
            on_stop_failure=self._stop_unresponsive,
        )
        return CommandResult(stdout, stderr, code)

    async def run_limited(
        self, command: str, timeout: float, max_chars: int | None
    ) -> CommandResult:
        """Execute ``command`` with streaming output capped at ``max_chars``.

        Args:
            command: Shell command string evaluated inside the container.
            timeout: Command timeout in seconds.
            max_chars: Maximum characters retained per output stream, or
                ``None`` for unbounded output.

        Returns:
            ``CommandResult`` with streams capped during reading.
        """
        return await self.run(command, timeout, max_chars=max_chars)

    async def _stop_unresponsive(self) -> None:
        """Restart the container when cooperative stdin shutdown fails to finish.

        Raises:
            asyncio.CancelledError: Always raised to abort the caller after
                restarting the container or reporting restart failure.
        """
        try:
            _, stderr, code = await run_process(
                [self.docker, "restart", "--time", "0", self.name], timeout=15
            )
            if code:
                detail = stderr.strip() or f"exit code {code}"
                raise RuntimeError(f"docker restart failed: {detail}")
        except Exception as error:
            raise asyncio.CancelledError(
                f"Docker could not confirm the command stopped: {error}"
            ) from error
        raise asyncio.CancelledError("Docker restarted the sandbox after the command failed to stop")

    async def read(self, path: str) -> bytes:
        """Read raw bytes from ``path`` inside the container via ``base64``.

        Args:
            path: Path relative to ``self.workdir`` or absolute container path.

        Returns:
            Decoded raw file contents.

        Raises:
            FileNotFoundError: If ``path`` does not exist inside the container.
            IsADirectoryError: If ``path`` refers to a directory.
            OSError: If ``docker exec ... base64`` fails for any other reason.
        """
        # Encode as base64 so binary bytes survive text stream decoding intact.
        stdout, stderr, code = await run_process(
            [self.docker, "exec", "-w", self.workdir, self.name, "base64", "--", path]
        )
        if code:
            detail = stderr.strip()
            if "No such file or directory" in detail:
                raise FileNotFoundError(detail)
            if "Is a directory" in detail:
                raise IsADirectoryError(detail)
            raise OSError(detail)
        return base64.b64decode(stdout)

    async def write(self, path: str, data: bytes) -> None:
        """Write raw bytes to ``path`` inside the container via ``stdin``.

        Args:
            path: Destination path relative to ``self.workdir`` or absolute
                container path; missing parent directories are created.
            data: Raw byte payload piped to ``cat`` inside the container.

        Raises:
            OSError: If creating parent directories or writing fails.
        """
        command = f"mkdir -p -- \"$(dirname -- {shlex.quote(path)})\" && cat > {shlex.quote(path)}"
        _, stderr, code = await run_process(
            [self.docker, "exec", "-i", "-w", self.workdir, self.name, "sh", "-c", command],
            stdin=data,
        )
        if code:
            raise OSError(stderr.strip())
