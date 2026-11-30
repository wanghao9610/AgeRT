"""Entry point for running the interactive terminal CLI via ``python -m agert.app.cli``.

Loads a JSON ``CLIConfig`` (interpolating ``${VAR}`` environment references),
verifies that standard input and output are attached to an interactive terminal,
and starts the ``CLI`` event loop. Its ``load`` helper is also reused by the
``agert.app.web`` and ``agert.app.mcp`` entry points.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from typing import TYPE_CHECKING, TypeVar

from agert.app.launch import add_cwd, prepare_config
from agert.configs import CLIConfig
from agert.utils.files.persistence import read_config

from .app import CLI

if TYPE_CHECKING:
    from collections.abc import Sequence
    import os

    from agert.core.config import Config

_C = TypeVar("_C", bound="Config")


def load(path: str | os.PathLike[str], cls: type[_C] = CLIConfig) -> _C:
    """Read a JSON config file and instantiate the target configuration class.

    Resolves environment variable placeholders via ``read_config`` and exits
    with an error message if a required variable is unset, avoiding a noisy
    traceback on startup.

    Args:
        path: Filesystem path to the JSON configuration file.
        cls: ``Config`` subclass to construct via ``from_dict``.

    Returns:
        Populated configuration instance of ``cls``.
    """
    try:
        data = read_config(path)
    except LookupError as error:
        # Surface missing env-var errors cleanly instead of dumping a traceback.
        sys.exit(str(error))
    return cls.from_dict(data)


def main(argv: Sequence[str] | None = None) -> None:
    """Parse CLI arguments, verify an interactive TTY, and run the ``CLI`` app.

    Args:
        argv: Optional CLI argument sequence overriding ``sys.argv[1:]``.
    """
    parser = argparse.ArgumentParser(prog="agert", description="Chat with an agent.")
    parser.add_argument("--config", required=True, help="JSON file of a CLIConfig")
    add_cwd(parser)
    args = parser.parse_args(argv)
    # prompt_toolkit requires an interactive TTY for raw key handling and cursor control.
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        sys.exit("the interface needs a terminal")
    config = prepare_config(args.config, args.cwd)
    asyncio.run(CLI(load(config)).run())


if __name__ == "__main__":
    main()
