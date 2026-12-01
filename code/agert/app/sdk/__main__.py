"""Run a series of prompts in one SDK session and print the streamed replies."""

from __future__ import annotations

import argparse
import asyncio
import json
from datetime import datetime
from typing import TYPE_CHECKING

from agert.app.launch import add_cwd, prepare_config

from .client import Client, load_config
from .schema import EventKind, RunError

if TYPE_CHECKING:
    import os
    from collections.abc import Sequence

    from agert.core.session import Event
    from agert.plugins.cli import Approval


def now() -> str:
    """The current date and time."""
    return datetime.now().isoformat(timespec="seconds")


async def approve(approval: Approval) -> bool:
    """Prompt on stdin to approve or deny a guarded tool invocation.

    Args:
        approval: Pending tool call metadata and active session context.

    Returns:
        ``True`` when the user enters ``"y"`` (case-insensitive), else ``False``.
    """
    args = json.dumps(approval.args, ensure_ascii=False, indent=2)
    question = f"\nRun {approval.name}? {args}\n[y/N] "
    # In a thread, so that the agent's session goes on meanwhile.
    return (await asyncio.to_thread(input, question)).strip().lower() == "y"


async def _run(config_path: str | os.PathLike[str], prompts: list[str]) -> None:
    """Load ``config_path`` and run ``prompts`` sequentially in one ``Client`` session.

    Args:
        config_path: Filesystem path to the JSON configuration file.
        prompts: Ordered prompt strings sent to the agent in sequence.
    """
    config = load_config(config_path)
    async with Client(config, approve=approve, tools=[now]) as client:
        for prompt in prompts:
            try:
                async for event in client.send(prompt):
                    show(event)
            except RunError as error:
                print(f"\n{error}")


def show(event: Event) -> None:
    """Format and print one streamed SDK event to stdout.

    Args:
        event: Streamed ``Event`` produced by ``Client.send``.
    """
    if event.kind is EventKind.TEXT:
        print(event.data, end="", flush=True)
    elif event.kind is EventKind.TOOL_CALL:
        print(f"\n> {event.data.name} {json.dumps(event.data.args, ensure_ascii=False)}")
    elif event.kind is EventKind.END:
        result = event.data
        print(f"\n[{result.stop or 'done'}, {result.turns} turns, {result.usage.total} tokens]")


def main(argv: Sequence[str] | None = None) -> None:
    """Parse SDK arguments and run the prompts in order.

    Args:
        argv: Optional CLI argument sequence overriding ``sys.argv[1:]``.
    """
    parser = argparse.ArgumentParser(prog="agert-sdk", description="Run prompts in one agent session.")
    parser.add_argument("--config", required=True, help="JSON file of an AgentConfig")
    add_cwd(parser)
    parser.add_argument("prompts", metavar="PROMPT", nargs="+", help="prompt to send to the agent")
    args = parser.parse_args(argv)
    config = prepare_config(args.config, args.cwd)
    asyncio.run(_run(config, args.prompts))


if __name__ == "__main__":
    main()
