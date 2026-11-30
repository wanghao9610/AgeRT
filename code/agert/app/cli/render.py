"""Rich renderables and formatting helpers for the interactive CLI.

Builds terminal-ready Rich renderables for conversation turns, live streaming
thinking/tool previews, unified-style file diffs, approval prompts, context
charts, and full-session transcripts.
"""

from __future__ import annotations

import io
import json
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

from rich.cells import cell_len
from rich.console import Console, Group
from rich.markdown import CodeBlock, Heading, Markdown
from rich.padding import Padding
from rich.segment import Segment
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text

from agert.core.message import MediaBlock, ThinkBlock, ToolResultBlock
from agert.plugins.cli import EDITS
from agert.utils.files.paths import short_path as short_path
from agert.utils.process.output import COMMAND_RESULT as _COMMAND_RESULT
from agert.utils.serialization.json import display_json
from agert.utils.text.diff import diff_lines
from agert.utils.text.formatting import count as count, duration as duration
from agert.utils.text.formatting import visible_controls as _visible_controls
from agert.utils.text.markdown import split_stable as split_stable
from agert.utils.text.terminal import strip_padding

from . import theme

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from rich.console import ConsoleOptions, RenderableType, RenderResult
    from rich.markdown import MarkdownElement

    from agert.app.schema import Change, Live
    from agert.core.message import Message, ToolCallBlock
    from agert.core.model.schema import Usage
    from agert.plugins.cli.schema import Share
    from agert.plugins.tool.schema import ToolResult

# Default line caps for inline tool output, diff previews, and live thinking tails.
OUTPUT_LINES: int = 5
DIFF_LINES: int = 24
THOUGHT_LINES: int = 3

# Mapping from built-in tool name to display label and primary argument key.
TOOLS: dict[str, tuple[str, str]] = {
    "bash": ("Bash", "command"),
    "python": ("Python", "code"),
    "read_file": ("Read", "path"),
    "read_document": ("Document", "path"),
    "read_image": ("Image", "path"),
    "read_video": ("Video", "path"),
    "write_file": ("Write", "path"),
    "edit_file": ("Edit", "path"),
    "task": ("Task", "prompt"),
    "skill": ("Skill", "name"),
    "search": ("Search", "query"),
    "remember": ("Remember", "text"),
    "recall": ("Recall", "query"),
}


def new_console(**kwargs: Any) -> Console:
    """Create a Rich ``Console`` configured with the CLI theme.

    Args:
        **kwargs: Additional keyword arguments forwarded to ``rich.console.Console``.

    Returns:
        Configured ``Console`` instance with automatic highlighting disabled.
    """
    return Console(theme=theme.RICH, highlight=False, **kwargs)


def to_ansi(renderable: RenderableType, width: int) -> str:
    """Render a Rich renderable into a 24-bit ANSI string at ``width`` columns.

    Args:
        renderable: Rich object or string to render.
        width: Target terminal column width for wrapping and layout.

    Returns:
        Rendered output containing ANSI truecolor escape sequences.
    """
    console = new_console(
        file=io.StringIO(), force_terminal=True, color_system="truecolor", width=width
    )
    console.print(renderable)
    return console.file.getvalue()


class LeftHeading(Heading):
    """Markdown heading element rendered left-aligned without Rich's box frame."""

    def __rich_console__(
        self, console: Console, options: ConsoleOptions
    ) -> RenderResult:
        """Yield the heading text justified to the left edge.

        Args:
            console: Active Rich console performing rendering.
            options: Layout constraints for the current render pass.

        Yields:
            Left-justified ``Text`` renderable for the heading.
        """
        self.text.justify = "left"
        yield self.text


class PlainCode(CodeBlock):
    """Markdown code block rendered in the terminal palette without a background."""

    def __rich_console__(
        self, console: Console, options: ConsoleOptions
    ) -> RenderResult:
        """Yield syntax-highlighted code indented by two columns.

        Args:
            console: Active Rich console performing rendering.
            options: Layout constraints for the current render pass.

        Yields:
            Left-padded ``Syntax`` renderable using the terminal's default background.
        """
        yield Padding(code(str(self.text).rstrip(), self.lexer_name), (0, 0, 0, 2))


class Prose(Markdown):
    """Markdown renderer tailored for assistant prose with preserved line breaks.

    Attributes:
        elements: Element handler registry overriding headings and code blocks
            with ``LeftHeading`` and ``PlainCode``.
    """

    elements: ClassVar[dict[str, type[MarkdownElement]]] = {
        **Markdown.elements,
        "heading_open": LeftHeading,
        "fence": PlainCode,
        "code_block": PlainCode,
    }

    def __init__(self, text: str) -> None:
        """Parse ``text`` as Markdown and convert soft breaks into hard breaks.

        Args:
            text: Markdown source string to render.
        """
        super().__init__(text, code_theme="ansi_dark", hyperlinks=False)
        # Preserve single-newline breaks from model replies instead of collapsing them.
        for token in self.parsed:
            for child in token.children or ():
                if child.type == "softbreak":
                    child.type = "hardbreak"


class Hang:
    """Hanging-indent container placing ``mark`` before the first line of ``body``.

    Subsequent wrapped or multi-line rows align underneath the text following
    ``mark``, optionally keeping only the trailing ``tail`` lines.

    Attributes:
        mark: Prefix glyph followed by a single separating space.
        body: Inner Rich renderable wrapped to the remaining column budget.
        style: Rich style name applied to ``mark`` and hanging indentation.
        tail: Optional maximum number of trailing lines to keep, or ``None``
            to render all lines.
    """

    def __init__(
        self,
        mark: str,
        body: RenderableType,
        style: str = "",
        *,
        tail: int | None = None,
    ) -> None:
        """Initialize a hanging-indent renderable.

        Args:
            mark: Leading marker glyph or string placed on the first line.
            body: Inner Rich renderable displayed beside the marker.
            style: Optional Rich style applied to the marker and indent cells.
            tail: When set, render only the last ``tail`` lines of ``body``.
        """
        self.mark: str = mark + " "
        self.body: RenderableType = body
        self.style: str = style
        self.tail: int | None = tail

    def __rich_console__(
        self, console: Console, options: ConsoleOptions
    ) -> RenderResult:
        """Render ``body`` with a hanging prefix and stripped trailing whitespace.

        Args:
            console: Active Rich console performing rendering.
            options: Layout constraints for the current render pass.

        Yields:
            Rich ``Segment`` instances forming each rendered line.
        """
        indent = cell_len(self.mark)
        style = console.get_style(self.style) if self.style else None
        inner = options.update(width=max(1, options.max_width - indent))
        lines = console.render_lines(self.body, inner, pad=False)
        if self.tail is not None:
            lines = lines[-self.tail:]
        for index, line in enumerate(lines):
            line = strip_padding(line)
            if index == 0:
                yield Segment(self.mark, style)
            elif line:
                yield Segment(" " * indent, style)
            yield from line
            yield Segment.line()


def code(text: str, lexer: str) -> Syntax:
    """Build a wrapped ``Syntax`` block using the terminal's default background.

    Args:
        text: Source code text to highlight.
        lexer: Pygments lexer name; falls back to ``"text"`` when empty.

    Returns:
        Configured ``rich.syntax.Syntax`` renderable.
    """
    return Syntax(
        text, lexer or "text", theme="ansi_dark", background_color="default", word_wrap=True
    )


def tokens(usage: Usage) -> str:
    """Format input and output token counts with directional arrow indicators.

    Args:
        usage: Token accounting record to format.

    Returns:
        Summary string in the form ``"↑ <in> ↓ <out>"``.
    """
    return f"↑ {count(usage.input)} ↓ {count(usage.output)}"


def model_name(model: Any) -> str:
    """Return the display name for a model instance or fallback to its class name.

    Args:
        model: Model backend instance or test double.

    Returns:
        Configured ``model.model`` identifier when present, else the type name.
    """
    return getattr(model, "model", type(model).__name__)


def welcome(model: Any) -> Group:
    """Build the startup banner showing the gradient logo, model metadata, and tips.

    Args:
        model: Active model backend whose name, thinking, and effort settings
            are displayed beside the logo.

    Returns:
        Rich ``Group`` containing the padded banner and shortcut hint line.
    """
    details = [model_name(model)]
    if getattr(model, "thinking", None) is not None:
        details.append("thinking" if model.thinking else "no thinking")
    if getattr(model, "effort", None):
        details.append(f"{model.effort} effort")
    side = (
        Text.assemble(("AgeRT", "bold"), ("  agent runtime", "muted")),
        Text(" · ".join(details), "muted"),
        Text(short_path(Path.cwd()), "muted"),
    )
    table = Table.grid(padding=(0, 3, 0, 0))
    for row, text in zip(theme.LOGO, side):
        logo = Text()
        # Apply a horizontal gradient from ACCENT to IRIS across each logo row.
        for column, char in enumerate(row):
            logo.append(char, f"bold {theme.blend(column / (len(row) - 1))}")
        table.add_row(logo, text)
    tip = Text.assemble(
        ("/help", "accent"), " for commands · ", ("shift+tab", "accent"),
        " to change permissions · ", ("esc", "accent"), " to interrupt", style="muted",
    )
    return Group("", Padding(table, (0, 0, 0, 1)), "", Padding(tip, (0, 0, 0, 1)))


def user(text: str) -> Group:
    """Render a user prompt turn with a prompt glyph and shaded background lines.

    Args:
        text: Raw user input text.

    Returns:
        Rich ``Group`` with leading blank spacing and a hanging prompt block.
    """
    # Append a trailing space on each line so background shading extends past text.
    body = Text("\n").join(Text(f"{line} ", "user") for line in text.split("\n"))
    return Group("", Hang(theme.PROMPT, body, "user.mark"))


def assistant(text: str, first: bool = True) -> Group:
    """Render an assistant prose chunk with an optional leading dot marker.

    Args:
        text: Markdown reply text to render.
        first: Whether this chunk starts a new reply (``True`` shows ``DOT``;
            ``False`` continues a spilled reply with blank indentation).

    Returns:
        Rich ``Group`` containing the rendered Markdown inside a ``Hang`` block.
    """
    body = Prose(text.strip("\n"))
    return Group("", Hang(theme.DOT if first else " ", body))


def thought(seconds: float) -> Group:
    """Render the collapsed reasoning indicator emitted after a thinking phase.

    Args:
        seconds: Time spent in the thinking phase.

    Returns:
        Rich ``Group`` displaying the elapsed thinking duration and transcript hint.
    """
    return Group(
        "", Text(f"{theme.SPARK} Thought for {duration(seconds)} · Ctrl+O for transcript", "thought")
    )


def branch(body: RenderableType, style: str = "muted") -> Hang:
    """Indent ``body`` under a tree-branch glyph belonging to the item above it.

    Args:
        body: Child renderable to attach beneath a tool call or heading.
        style: Rich style applied to the branch glyph.

    Returns:
        ``Hang`` container prefixed with the indented branch glyph.
    """
    return Hang(f"  {theme.BRANCH} ", body, style)


def notice(text: str, style: str = "muted") -> Hang:
    """Render a single-line status notice nested under a branch glyph.

    Args:
        text: Notice text to display.
        style: Rich style applied to both the text and branch glyph.

    Returns:
        ``Hang`` renderable from ``branch``.
    """
    return branch(Text(text, style))


def title(name: str, args: Mapping[str, Any]) -> tuple[str, str]:
    """Compute a human-readable label and single-line summary for a tool call.

    Args:
        name: Registered tool name (possibly MCP-namespaced with ``"__"``).
        args: Argument mapping supplied to the tool call.

    Returns:
        Two-tuple of ``(label, detail)`` truncated to a single line of at most
        160 characters.
    """
    if name in TOOLS:
        label, key = TOOLS[name]
        detail = str(args.get(key, ""))
        if key == "path" and Path(detail).is_relative_to(Path.cwd()):
            detail = str(Path(detail).relative_to(Path.cwd()))
    else:
        label = name.replace("__", " · ")
        detail = ", ".join(f"{k}: {display_json(v)}" for k, v in args.items())
    lines = detail.strip().split("\n")
    detail = lines[0] + (" …" if len(lines) > 1 else "")
    return label, detail if len(detail) <= 160 else detail[:159] + "…"


def tool_call(name: str, args: Mapping[str, Any], style: str = "muted") -> Hang:
    """Render a tool invocation header with a status dot and argument summary.

    Args:
        name: Registered tool name.
        args: Tool call arguments mapping.
        style: Rich style applied to the leading status dot.

    Returns:
        ``Hang`` renderable containing the bold tool label and parenthesized detail.
    """
    label, detail = title(name, args)
    body = Text.assemble((label, "bold"), f"({detail})" if detail else "")
    return Hang(theme.DOT, body, style)


def tool_result(
    name: str,
    args: Mapping[str, Any],
    result: ToolResultBlock | ToolResult,
    change: Change | None = None,
    limit: int | None = OUTPUT_LINES,
) -> Hang:
    """Render a tool result beneath its call header, clipped unless ``limit`` is ``None``.

    Args:
        name: Registered name of the executed tool.
        args: Tool call argument mapping kept for interface symmetry.
        result: Result block returned by the tool execution.
        change: Optional before/after file snapshot used to render a diff.
        limit: Maximum number of output lines to show inline, or ``None`` to
            show the full output/diff.

    Returns:
        Branch-indented ``Hang`` renderable representing the formatted result.
    """
    text = "".join(getattr(block, "text", f"[{block.kind}]") for block in result.blocks)
    command = _COMMAND_RESULT.fullmatch(text)
    if command:
        stdout, stderr, status = command.groups()
        parts: list[RenderableType] = (
            [Text(f"Exit code {status}", "bad")] if status != "0" else []
        )
        output = "\n".join(part.rstrip() for part in (stdout, stderr) if part.strip())
        if output:
            parts.append(_clip(Text.from_ansi(output), limit))
        return branch(Group(*parts) if parts else Text("(no output)", "muted"))
    if result.is_error:
        return branch(_clip(Text(text, "bad"), limit))
    if name == "read_file" and limit is not None:
        lines = len(text.splitlines())
        return notice(f"Read {lines} line{'s' * (lines != 1)}")
    if change is not None:
        return branch(diff(change, DIFF_LINES if limit is not None else None))
    return branch(_clip(Text(text), limit) if text.strip() else Text("(no output)", "muted"))


def _clip(text: Text, limit: int | None) -> Text | Group:
    """Truncate ``text`` after ``limit`` lines and append a transcript hint.

    Args:
        text: Rich ``Text`` block to potentially truncate.
        limit: Maximum number of leading lines to retain, or ``None`` for no cap.

    Returns:
        Original ``Text`` when within budget, or a ``Group`` with a ``_more``
        overflow indicator.
    """
    lines = text.split("\n")
    if limit is None or len(lines) <= limit + 1:
        return text
    return Group(Text("\n").join(lines[:limit]), _more(len(lines) - limit))


def _more(lines: int) -> Text:
    """Build the overflow indicator line showing how many lines were hidden.

    Args:
        lines: Number of omitted lines.

    Returns:
        Muted ``Text`` informing the user about the ``ctrl+o`` transcript view.
    """
    return Text(f"… +{lines} lines (ctrl+o for the transcript)", "muted")


def diff(change: Change, limit: int | None = DIFF_LINES) -> Group:
    """Render a contextual line diff with line numbers and summary counts.

    Args:
        change: Before/after file text pair to compare.
        limit: Maximum number of diff rows to display, or ``None`` for all rows.

    Returns:
        Rich ``Group`` starting with ``+added / -removed`` totals followed by
        styled diff lines and an optional truncation indicator.
    """
    rows, added, removed = diff_lines(change.before, change.after)
    parts: list[RenderableType] = [
        Text.assemble((f"+{added}", "good"), "  ", (f"-{removed}", "bad"))
    ]
    shown = rows if limit is None or len(rows) <= limit + 1 else rows[:limit]
    width = max((len(str(number)) for number, _, _ in shown if number), default=1)
    styles = {"+": "diff.add", "-": "diff.del", " ": "muted"}
    for number, sign, line in shown:
        if number is not None:
            if not line.endswith("\n"):
                line += " [no newline]"
            line = _visible_controls(line.removesuffix("\n"))
        # Trailing space keeps background-highlighted diff rows visually padded.
        line = f"{number or '':>{width}} {sign} {line.expandtabs(4)} "
        parts.append(Text(line, styles[sign], overflow="fold"))
    if len(shown) < len(rows):
        parts.append(_more(len(rows) - len(shown)))
    return Group(*parts)


def request(
    name: str,
    args: Mapping[str, Any],
    change: Change | None,
    limit: int | None,
) -> Group:
    """Render an interactive tool-approval request preview or full review view.

    Args:
        name: Name of the tool requesting confirmation.
        args: Parsed tool argument mapping.
        change: Optional file edit diff associated with the tool call.
        limit: Line cap for inline preview; ``None`` shows full diffs, code,
            and raw JSON arguments for the ``ctrl+o`` review pager.

    Returns:
        Rich ``Group`` formatted for the approval panel or full-screen pager.
    """
    label, _ = title(name, args)
    if change is not None:
        path = _visible_controls(str(args.get("path", "")))
        body: RenderableType = Group(Text(path, "bold"), diff(change, limit))
    elif name in ("bash", "python"):
        command = _visible_controls(str(args.get(TOOLS[name][1], "")))
        body = _clip_code(command, name, limit)
    else:
        body = _clip_code(json.dumps(args, indent=2), "json", limit)
    # In full review mode (limit is None), include raw JSON args below diffs/code.
    if limit is None and (change is not None or name in ("bash", "python")):
        body = Group(body, "", Text("Arguments", "bold"), code(json.dumps(args, indent=2), "json"))
    return Group(Text(f" {label}", "title"), "", Padding(body, (0, 0, 0, 3)), "")


def _clip_code(text: str, lexer: str, limit: int | None) -> Syntax | Group:
    """Syntax-highlight ``text``, optionally clipping after ``limit`` lines.

    Args:
        text: Source code or JSON payload to highlight.
        lexer: Pygments lexer identifier.
        limit: Maximum number of lines to render, or ``None`` for unlimited.

    Returns:
        ``Syntax`` renderable when within budget, or a ``Group`` appending a
        muted hidden-line count.
    """
    lines = text.split("\n")
    if limit is None or len(lines) <= limit + 1:
        return code(text, lexer)
    return Group(code("\n".join(lines[:limit]), lexer), Text(f"… +{len(lines) - limit} lines", "muted"))


def question(title: str) -> Group:
    """Render the header block for an interactive command question prompt.

    Args:
        title: Question title displayed above selectable options.

    Returns:
        Rich ``Group`` containing the styled title and a trailing spacer line.
    """
    return Group(Text(f" {title}", "title"), "")


def options(name: str) -> tuple[str, str, str]:
    """Build the three approval prompt choices in ``Answer`` enum order.

    Args:
        name: Tool name awaiting approval.

    Returns:
        Tuple of ``(yes, always, no)`` option strings matching ``Answer`` indices.
    """
    if name in EDITS:
        always = "Yes, and accept all edits this session"
    else:
        always = f"Yes, and don't ask again for {title(name, {})[0]} this session"
    return ("Yes", always, "No, and tell AgeRT what to do differently (esc)")


def source(text: str, language: str, limit: int | None = 300) -> Group:
    """Render a padded source-code block, capped at ``limit`` lines by default.

    Args:
        text: Code contents to highlight.
        language: Pygments lexer name for syntax highlighting.
        limit: Maximum number of lines to display, or ``None`` for unlimited.

    Returns:
        Rich ``Group`` with leading spacing and two-column left padding.
    """
    return Group("", Padding(_clip_code(text, language, limit), (0, 0, 0, 2)))


def chart(shares: Sequence[Share], free: int | None, cells: int = 60) -> Group:
    """Render a segmented context-budget bar alongside a token breakdown table.

    Args:
        shares: Ordered sequence of context categories and their token counts.
        free: Remaining free context tokens, or ``None`` / ``0`` to omit.
        cells: Total character width of the proportional bar.

    Returns:
        Rich ``Group`` containing the bar and an aligned legend table.
    """
    total = sum(share.tokens for share in shares) + (free or 0)
    parts = [
        (share.name, share.tokens, color, "█")
        for share, color in zip(shares, theme.SERIES)
        if share.tokens
    ]
    if free:
        parts.append(("free", free, theme.MUTED, "░"))
    bar, grid = Text(), Table.grid(padding=(0, 3, 0, 0))
    grid.add_column()
    grid.add_column(justify="right")
    grid.add_column(justify="right")
    start = 0.0
    for name, size, color, fill in parts:
        # Track cumulative endpoints so rounding errors do not alter bar width.
        end = round(start + size * cells / total, 6)
        bar.append(fill * max(1, round(end) - round(start)), color)
        start = end
        label = Text.assemble((fill, color), f" {name}")
        share = f"{size / total:.0%}" if size * 100 >= total else "<1%"
        grid.add_row(label, f"~{count(size)}", Text(share, "muted"))
    return Group("", Padding(Group(bar, "", grid), (0, 0, 0, 2)))


def live(state: Live) -> Group:
    """Render the live activity region for an in-progress agent run.

    Args:
        state: Mutable ``Live`` snapshot tracking streamed text, thinking,
            active tool call, and recent subagent calls.

    Returns:
        Rich ``Group`` combining active previews above the animated spinner.
    """
    parts: list[RenderableType] = []
    if state.text.strip():
        parts.append(assistant(state.text, first=not state.spilled))
    # Hide the live thinking preview once visible text starts streaming, while
    # keeping state.thought intact so Interface.model_wrote can flush it on spill.
    if state.first is None and (thought := state.thought.strip()):
        parts.append(Hang(theme.SPARK, Text(_visible_controls(thought), "thought"), tail=THOUGHT_LINES))
    if state.call is not None:
        parts += ["", tool_call(state.call.name, state.call.args)]
        for name, args in state.children[-3:]:
            label, detail = title(name, args)
            parts.append(notice(f"{label}({detail})"))
    return Group(*parts, "", spinner(state))


def spinner(state: Live) -> Text:
    """Render the animated status spinner, phase label, and elapsed timer.

    Args:
        state: Live run state containing ``started`` timestamp and ``phase``.

    Returns:
        Styled ``Text`` line with an animated glyph and color-swept phase name.
    """
    elapsed = time.monotonic() - state.started
    text = Text()
    text.append(theme.SPINNER[int(elapsed * 10) % len(theme.SPINNER)] + " ", "mark")
    # Sweep a smooth color wave across the phase label over time.
    for index, char in enumerate(f"{state.phase}…"):
        wave = (elapsed * 1.2 - index * 0.08) % 2
        text.append(char, theme.blend(wave if wave <= 1 else 2 - wave))
    text.append(f" ({int(elapsed)}s · esc to interrupt)", "muted")
    return text


def transcript(messages: Iterable[Message]) -> Group:
    """Render the complete conversation history without output or diff clipping.

    Args:
        messages: Chronological sequence of conversation ``Message`` objects.

    Returns:
        Rich ``Group`` containing all user prompts, thinking blocks, tool calls,
        unclipped tool outputs, and assistant replies.
    """
    parts: list[RenderableType] = []
    calls: dict[str, ToolCallBlock] = {}
    for message in messages:
        if message.role == "user":
            media = [
                f"[{b.mime}: {b.meta.get('name') or b.meta.get('caption') or ('inline' if b.uri.startswith('data:') else b.uri)}]"
                for b in message.blocks
                if isinstance(b, MediaBlock)
            ]
            body = message.text
            if media:
                body = (body + "\n" if body else "") + " ".join(media)
            parts.append(user(body))
            continue
        for block in message.blocks:
            if isinstance(block, ThinkBlock):
                if block.text.strip():
                    parts += ["", Hang(theme.SPARK, Text(block.text.strip(), "thought"))]
            elif isinstance(block, ToolResultBlock):
                call = calls.get(block.id)
                call_name = call.name if call is not None else (block.name or "tool")
                call_args = call.args if call is not None else {}
                parts += [
                    "",
                    tool_call(call_name, call_args, "bad" if block.is_error else "good"),
                    tool_result(call_name, call_args, block, limit=None),
                ]
        if message.role == "assistant" and message.text.strip():
            parts.append(assistant(message.text))
        calls.update((call.id, call) for call in message.calls)
    return Group(*parts)
