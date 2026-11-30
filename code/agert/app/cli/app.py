"""Terminal ``CLI`` implementation bridging ``Interface`` state with ``Screen`` UI.

Manages the outer session-restart loop, dispatches user approvals and slash-command
output into terminal scrollback above the live ``prompt_toolkit`` region, and
formats agent lifecycle events (thinking, replies, tool calls, notices, and
usage summaries) via ``agert.app.cli.render``.
"""

from __future__ import annotations

import asyncio
import sys
from typing import TYPE_CHECKING, Any

from prompt_toolkit.patch_stdout import patch_stdout
from rich.console import Group
from rich.padding import Padding
from rich.table import Table
from rich.text import Text

from agert.app.base import Interface, settle
from agert.core.model.schema import Usage
from agert.plugins.cli import Answer

from . import render, theme
from .schema import SHORTCUTS, Pending
from .screen import Screen

if TYPE_CHECKING:
    from collections.abc import Coroutine, Sequence

    from prompt_toolkit.input import Input
    from prompt_toolkit.output import Output
    from rich.console import Console, RenderableType

    from agert.configs import CLIConfig
    from agert.core.message import ToolCallBlock, ToolResultBlock
    from agert.plugins.cli import Share
    from agert.plugins.media.schema import IngestedAttachment
    from agert.plugins.tool.schema import ToolResult

    from .schema import Change

__all__ = ["CLI", "settle"]

# Maximum trailing characters retained for the live thinking preview.
THOUGHT_CHARS: int = 2048


class CLI(Interface):
    """Interactive terminal frontend implementing ``agert.app.base.Interface``.

    Coordinates a ``rich.console.Console`` for scrollback printing with a
    ``Screen`` managing the live bottom prompt, status footer, and interactive
    selection overlays.

    Attributes:
        shortcuts: Key-binding help rows displayed by ``/help`` and ``?``.
        console: ``rich`` console bound to the original ``stdout`` stream before
            ``patch_stdout`` redirection.
        screen: ``Screen`` instance owning the ``prompt_toolkit`` layout and
            input buffer.
    """

    shortcuts: tuple[tuple[str, str], ...] = SHORTCUTS

    def __init__(
        self,
        cfg: CLIConfig,
        input: Input | None = None,
        output: Output | None = None,
        console: Console | None = None,
    ) -> None:
        """Initialize the terminal CLI frontend and its underlying agent.

        Args:
            cfg: Top-level ``CLIConfig`` providing agent configuration and
                optional prompt history path.
            input: Optional ``prompt_toolkit`` input stream override, mainly for
                automated terminal tests.
            output: Optional ``prompt_toolkit`` output stream override, mainly
                for automated terminal tests.
            console: Optional ``rich`` console override; defaults to a new
                console targeting the current ``sys.stdout``.
        """
        super().__init__(cfg)
        # Capture sys.stdout now because patch_stdout redirects it during Screen.run().
        self.console: Console = console or render.new_console(file=sys.stdout)
        self.screen: Screen = Screen(self, cfg.history, input, output)

    async def run(self) -> None:
        """Run interactive agent sessions until the user exits without restarting.

        Each loop iteration opens a fresh agent session, resets transient UI
        queues, runs the ``Screen`` event loop under ``patch_stdout``, cancels
        any leftover background work on teardown, and accumulates token usage
        and turn counts for the final exit summary.
        """
        restart, usage, turns = True, Usage(), 0
        while restart:
            async with self.agent.session() as session:
                self.session = session
                self.context = 0
                self.queue.clear()
                self.attachments.clear()
                self.shell.clear()
                self.console.print(render.welcome(self.agent.model))
                try:
                    # Raw mode preserves ANSI sequences emitted by rich when printing above the prompt.
                    with patch_stdout(raw=True):
                        restart = await self.screen.run()
                finally:
                    await self._abandon()
                usage, turns = usage + session.usage, turns + session.turn
            if restart:
                self.console.clear()
        self.console.print(
            Group(
                "",
                Text(f" {theme.SPARK} {turns} turns · {render.tokens(usage)}", "muted"),
                "",
            )
        )

    async def _abandon(self) -> None:
        """Cancel and await any background agent task left running on screen exit."""
        if self.work is not None:
            self.work.cancel()
            await asyncio.wait({self.work})
        self.work = self.live = self.pending = None
        self.working = False

    def print(self, *renderables: RenderableType) -> None:
        """Print renderables into terminal scrollback above the live region.

        Args:
            *renderables: ``rich`` renderables or strings printed in order.
        """
        self.screen.print(*renderables)

    def refresh(self) -> None:
        """Trigger a redraw of the ``prompt_toolkit`` screen."""
        self.screen.app.invalidate()

    def _spawn(self, work: Coroutine[Any, Any, Any]) -> None:
        """Schedule a coroutine as a ``prompt_toolkit`` background task.

        Args:
            work: Coroutine representing a submitted prompt, shell run, or
                slash command.
        """
        self.screen.app.create_background_task(work)

    # What the user does.

    def answer(self, index: int | None) -> None:
        """Resolve the currently pending interactive question or approval.

        Args:
            index: Zero-based selected option index, or ``None`` if dismissed
                with no escape fallback.
        """
        # Guard against duplicate resolution from rapid keypresses.
        if not self.pending.answer.done():
            self.pending.answer.set_result(index)

    # What a command does.

    def say(self, text: str, error: bool = False) -> None:
        """Display a status or error notice line above the prompt.

        Args:
            text: Message text to display.
            error: Whether to style the notice as an error rather than muted.
        """
        self.print("", render.notice(text, "bad" if error else "muted"))

    def show(self, rows: Sequence[tuple[str, str]]) -> None:
        """Render a two-column labeled table in terminal scrollback.

        Args:
            rows: Sequence of ``(label, description)`` pairs.
        """
        grid = Table.grid(padding=(0, 3, 0, 0))
        for name, text in rows:
            grid.add_row(Text(name, "accent"), Text(text, "muted"))
        self.print("", Padding(grid, (0, 0, 0, 2)))

    def chart(self, shares: Sequence[Share], free: int | None = None) -> None:
        """Print a token-budget breakdown bar and legend table.

        Args:
            shares: Ordered ``Share`` segments comprising active context usage.
            free: Optional remaining context capacity in tokens, or ``None``.
        """
        self.print(render.chart(shares, free))

    def code(self, text: str, language: str) -> None:
        """Print a syntax-highlighted code or diff snippet.

        Args:
            text: Source, JSON, or diff text to display.
            language: Pygments/rich lexer name for syntax highlighting.
        """
        self.print(render.source(text, language))

    def fill(self, text: str) -> None:
        """Populate the prompt input buffer with ``text`` for editing.

        Args:
            text: Draft input placed into the prompt buffer.
        """
        self.screen.fill(text)

    def exit(self, restart: bool = False) -> None:
        """Exit the current ``Screen`` run, optionally requesting a restart.

        Args:
            restart: Whether ``run`` should immediately start a new session.
        """
        self.screen.exit(restart)

    # What the agent does.

    def model_thought(self, text: str) -> None:
        """Append streamed reasoning text and bound the live preview buffer.

        Args:
            text: Incremental reasoning/thinking chunk emitted by the model.
        """
        super().model_thought(text)
        if self.live is not None:
            # Keep only the trailing window so live rendering stays O(1) per frame.
            self.live.thought = self.live.thought[-THOUGHT_CHARS:]

    def _show_input(
        self,
        text: str,
        shell: bool = False,
        attachments: Sequence[IngestedAttachment] = (),
    ) -> None:
        """Render a submitted user prompt or ``!`` shell command line.

        Args:
            text: Submitted prompt text (including ``!`` prefix for shell runs).
            shell: Unused in the terminal CLI; preserved for ``Interface``
                compatibility.
            attachments: Staged ``IngestedAttachment`` objects auto-attached
                from ``@file`` mentions.
        """
        if text:
            self.print(render.user(text))
        if attachments:
            labels = ", ".join(
                f"{item.label} ({item.summary})" if item.summary else item.label
                for item in attachments
            )
            self.print(render.notice(f"Attached {labels}"))

    def _show_output(self, result: ToolResult) -> None:
        """Render the output of a user-initiated ``!`` shell command.

        Args:
            result: Formatted bash ``ToolResult`` from the subprocess run.
        """
        self.print(render.tool_result("bash", {}, result))

    def _show_thought(self, text: str, seconds: float) -> None:
        """Print a compact summary line for a completed thinking phase.

        Args:
            text: Accumulated thinking text (unused in the compact summary).
            seconds: Duration of the thinking phase in seconds.
        """
        self.print(render.thought(seconds))

    def _show_reply(self, text: str, first: bool = True) -> None:
        """Print finalized Markdown blocks of an assistant reply.

        Args:
            text: Reply Markdown text to render.
            first: Whether this chunk begins the reply (shows the leading dot).
        """
        self.print(render.assistant(text, first=first))

    def _show_call(
        self,
        call: ToolCallBlock,
        result: ToolResultBlock | None = None,
        change: Change | None = None,
        children: Sequence[tuple[str, dict[str, Any]]] = (),
    ) -> None:
        """Print a tool invocation and, when finished, its result and child count.

        Args:
            call: Tool invocation emitted by the assistant.
            result: Completed tool result, or ``None`` if the run stopped before
                the tool finished.
            change: Optional precomputed file diff for edit/write tools.
            children: Recorded ``(name, args)`` pairs for nested subagent calls.
        """
        if result is None:
            self.print("", render.tool_call(call.name, call.args, "warn"))
            return
        shown: list[RenderableType] = [
            "",
            render.tool_call(
                call.name, call.args, "bad" if result.is_error else "good"
            ),
            render.tool_result(call.name, call.args, result, change),
        ]
        if children:
            calls = len(children)
            shown.insert(2, render.notice(f"{calls} tool call{'s' * (calls != 1)}"))
        self.print(*shown)

    def _show_notice(self, text: str, style: str) -> None:
        """Print a styled status notice below the active turn.

        Args:
            text: Notice message text.
            style: ``rich`` theme style key (such as ``"warn"`` or ``"bad"``).
        """
        self.print(render.notice(text, style))

    def _show_end(self, seconds: float, usage: Usage) -> None:
        """Print turn elapsed duration and token counts at turn completion.

        Args:
            seconds: Total wall-clock seconds taken by the turn.
            usage: Token ``Usage`` spent during the turn.
        """
        text = f"{theme.SPARK} {render.duration(seconds)} · {render.tokens(usage)}"
        self.print(Group("", Text(text, "muted")))

    def _give_back(self, text: str) -> None:
        """Restore an aborted prompt into the input buffer if still empty.

        Args:
            text: Original prompt text to restore when nothing was produced.
        """
        # Avoid overwriting draft text the user may have already started typing.
        if not self.screen.buffer.text:
            self.fill(text)

    # What the user is asked.

    def _set_pending(self, pending: Pending | None) -> None:
        """Update the active pending prompt and move keyboard focus accordingly.

        Args:
            pending: Newly active ``Pending`` prompt, or ``None`` when cleared.
        """
        super()._set_pending(pending)
        self.screen.focus()

    def _question(self, title: str, options: Sequence[str]) -> Pending:
        """Build a ``Pending`` prompt for a slash command's choice list.

        Args:
            title: Question heading shown above the selectable options.
            options: Ordered option labels presented to the user.

        Returns:
            ``Pending`` instance configured with a fixed title renderable.
        """
        return Pending(body=lambda limit: render.question(title), options=tuple(options))

    def _request(
        self, name: str, args: dict[str, Any], change: Change | None
    ) -> Pending:
        """Build a ``Pending`` approval prompt for a guarded tool call.

        Args:
            name: Registered tool name awaiting approval.
            args: Parsed JSON arguments supplied to the tool call.
            change: Precomputed file ``Change`` for diff previews, or ``None``.

        Returns:
            ``Pending`` instance supporting line-capped inline preview and full
            ``Ctrl+O`` pager review, defaulting to ``Answer.NO`` on escape.
        """
        return Pending(
            body=lambda limit: render.request(name, args, change, limit),
            question="Do you want to proceed?",
            options=tuple(render.options(name)),
            escape=Answer.NO.value,
            review=True,
        )
