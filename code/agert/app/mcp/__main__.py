"""Command-line entry point for launching the AgeRT MCP stdio server.

Usage: ``python -m agert.app.mcp --config config.json``.
"""

from __future__ import annotations

import argparse
import asyncio
from typing import TYPE_CHECKING

from agert.app.cli.__main__ import load
from agert.app.launch import add_cwd, prepare_config
from agert.configs import MCPConfig

from .app import MCP

if TYPE_CHECKING:
    from collections.abc import Sequence


def main(argv: Sequence[str] | None = None) -> None:
    """Parse CLI arguments, load ``MCPConfig``, and run the MCP stdio server.

    Args:
        argv: Optional CLI argument sequence overriding ``sys.argv[1:]``.
    """
    parser = argparse.ArgumentParser(
        prog="agert-mcp", description="Offer an agent to other programs over MCP, on stdio."
    )
    parser.add_argument("--config", required=True, help="JSON file of an MCPConfig")
    add_cwd(parser)
    args = parser.parse_args(argv)
    config = prepare_config(args.config, args.cwd)
    asyncio.run(MCP(load(config, MCPConfig)).run())


if __name__ == "__main__":
    main()
