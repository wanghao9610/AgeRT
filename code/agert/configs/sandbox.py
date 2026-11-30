"""Execution sandbox backend and plugin configurations.

Defines ``LocalSandboxConfig`` (host subprocesses), ``DockerSandboxConfig``
(per-session isolated containers), and ``SandboxPluginConfig`` (attaching a
sandbox resource to the session for tool execution).
"""

from __future__ import annotations

from dataclasses import dataclass
# Keep Any at runtime because agert.utils.serialization.convert.from_dict evaluates dataclass
# field hints via typing.get_type_hints(cls).
from typing import Any

from agert.core.config import Config


@dataclass(kw_only=True)
class LocalSandboxConfig(Config):
    """Sandbox configuration running subprocesses directly on the host machine.

    File tools enforce ``workdir`` boundaries, whereas shell and Python commands
    inherit the host user's permissions and filesystem visibility.

    Attributes:
        type: Registry key identifying the local sandbox (``"local"``).
        workdir: Initial working directory for commands; created automatically if
            missing.
        env: Optional environment variables merged into command subprocesses.
    """

    type: str = "local"
    # Initial working directory for commands; created on start if absent.
    workdir: str
    # Extra environment variables merged into subprocess environments.
    env: dict[str, str] | None = None


@dataclass(kw_only=True)
class DockerSandboxConfig(Config):
    """Sandbox configuration running one ephemeral Docker container per session.

    The container is started when the session opens and removed on close. Fields
    set to ``None`` omit the corresponding Docker CLI flag and defer to Docker
    defaults.

    Attributes:
        type: Registry key identifying the Docker sandbox (``"docker"``).
        image: Container image reference; must provide ``bash``, ``timeout``,
            ``base64``, and (for ``PythonToolConfig``) ``python3``.
        workdir: Working directory path inside the container.
        docker: Name or path of the Docker CLI executable.
        cpus: CPU quota passed to ``--cpus`` (for example ``2.0``), or
            ``None``.
        memory: Memory limit passed to ``--memory`` (for example ``"4g"``), or
            ``None``.
        shm_size: Shared memory size passed to ``--shm-size`` (for example
            ``"1g"``), or ``None``.
        pids_limit: Maximum container PID count passed to ``--pids-limit``, or
            ``None``.
        gpus: GPU selector passed to ``--gpus`` (such as ``"all"``, a count, or
            ``'"device=0,1"'`` with inner quotes), or ``None``.
        network: Docker network mode (``"none"`` disables networking; Docker
            defaults to ``"bridge"``), or ``None``.
        user: Container user specification (for example ``"1000:1000"``), or
            ``None`` to use the image default.
        read_only: Whether to mount the container root filesystem read-only;
            pair with a writable volume at ``workdir``.
        platform: Target platform passed to ``--platform`` (for example
            ``"linux/amd64"``), or ``None``.
        pull: Image pull policy passed to ``--pull`` (``"always"``,
            ``"missing"``, or ``"never"``), or ``None``.
        env: Environment variables injected into the container via ``-e``.
        volumes: Bind-mount specifications in ``"host:container[:ro]"`` form.
        run_args: Additional raw flags appended to ``docker run`` (for example
            ``("--cap-drop=ALL",)``).
    """

    type: str = "docker"
    # Container image must include bash, timeout, base64, and python3 for python tool.
    image: str
    # Working directory inside the container.
    workdir: str = "/workspace"
    # Docker CLI binary name or path.
    docker: str = "docker"

    # Resource limits.
    cpus: float | None = None
    memory: str | None = None
    shm_size: str | None = None
    pids_limit: int | None = None
    # Inner quotes (e.g. '"device=0,1"') are passed verbatim to Docker's --gpus flag.
    gpus: str | None = None

    # Network and filesystem isolation.
    # "none" disables networking; Docker's default "bridge" permits outbound access.
    network: str | None = None
    # UID/GID inside the container (e.g. "1000:1000"); None keeps image default.
    user: str | None = None
    # Mount root filesystem read-only; requires a writable volume for ``workdir``.
    read_only: bool = False

    # Image selection and container runtime options.
    platform: str | None = None
    # Pull policy: "always", "missing", or "never".
    pull: str | None = None
    env: dict[str, str] | None = None
    # Bind mounts formatted as "host-path:container-path[:ro]".
    volumes: tuple[str, ...] = ()
    # Extra flags forwarded verbatim to ``docker run``.
    run_args: tuple[str, ...] = ()


@dataclass(kw_only=True)
class SandboxPluginConfig(Config):
    """Plugin configuration attaching a sandbox backend to ``session.resources``.

    Attributes:
        type: Registry key identifying the sandbox plugin (``"sandbox"``).
        sandbox: Sandbox backend configuration dictionary resolved through
            ``SANDBOXES``.
    """

    type: str = "sandbox"
    # Sandbox backend configuration dictionary resolved via the SANDBOXES registry.
    sandbox: dict[str, Any]
