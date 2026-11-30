"""Command-line entry point for launching the AgeRT web UI server.

Run with ``python -m agert.app.web --config config.json`` to load a
``WebConfig``, apply optional host/port overrides, and start the ``Web``
asyncio application.
"""

from __future__ import annotations

import argparse
import asyncio
from typing import TYPE_CHECKING

from agert.app.cli.__main__ import load
from agert.app.launch import add_cwd, prepare_config
from agert.configs import WebConfig

from .app import Web

if TYPE_CHECKING:
    from collections.abc import Sequence


def main(argv: Sequence[str] | None = None) -> None:
    """Parse CLI arguments, configure ``WebConfig``, and run the web server.

    Args:
        argv: Optional CLI argument sequence overriding ``sys.argv[1:]``.
    """
    parser = argparse.ArgumentParser(prog="agert-web", description="Chat with an agent in a browser.")
    parser.add_argument("--config", required=True, help="JSON file of a WebConfig")
    add_cwd(parser)
    parser.add_argument("--host", help="address to listen on, instead of the configuration's")
    parser.add_argument("--port", type=int, help="port to listen on, instead of the configuration's")
    args = parser.parse_args(argv)

    # Resolve the config path before switching cwd, then load and validate it.
    config_path = prepare_config(args.config, args.cwd)
    config = load(config_path, WebConfig)
    # Explicit CLI flags override the bind host and port from the config file.
    if args.host is not None:
        config.host = args.host
    if args.port is not None:
        config.port = args.port

    asyncio.run(Web(config).run())


if __name__ == "__main__":
    main()
