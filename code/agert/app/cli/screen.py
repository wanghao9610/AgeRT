"""Interactive bottom-anchored prompt_toolkit screen for the CLI.

Completed conversation blocks are flushed into the terminal's native
scrollback above the live region, while active agent status, queued prompts,
permission/question pickers, and the multi-line input bar stay anchored at the
bottom of the terminal.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from shutil import which
from typing import TYPE_CHECKING

from prompt_toolkit.application import Application, run_in_terminal
from prompt_toolkit.buffer import Buffer
from prompt_toolkit.filters import Condition
from prompt_toolkit.formatted_text import ANSI
from prompt_toolkit.history import FileHistory, InMemoryHistory
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import (
    BufferControl,
    ConditionalContainer,
    Dimension,
    FormattedTextControl,
    HSplit,
    Layout,
    VSplit,
    Window,
    WindowAlign,
)
from prompt_toolkit.layout.processors import AfterInput, ConditionalProcessor
from prompt_toolkit.output.color_depth import ColorDepth
from rich.text import Text

from agert.app.schema import SHELL
from agert.utils.files.paths import PATHS as PATHS, find_paths as find_paths

from . import render, theme
from .schema import SHORTCUTS, Item

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import Any

    from prompt_toolkit.data_structures import Size
    from prompt_toolkit.formatted_text import AnyFormattedText, StyleAndTextTuples
    from prompt_toolkit.input import Input
    from prompt_toolkit.key_binding.key_processor import KeyPressEvent
    from prompt_toolkit.layout.containers import AnyContainer
    from prompt_toolkit.output import Output
    from rich.console import RenderableType

    from .app import CLI

# Maximum rows displayed in the completion menu.
MENU_ROWS: int = 8
PLACEHOLDER: str = "Ask anything, or / for commands"
MODE_LABELS: dict[str, str] = {"edits": "⏵⏵ accept edits on", "auto": "⏵⏵ approve all on"}


class Screen:
    """Full-width bottom-anchored terminal UI driven by ``prompt_toolkit``.

    Attributes:
        cli: Parent ``CLI`` controller owning session state and callbacks.
        menu: Current slash-command or ``@path`` completion suggestions.
        index: Selected row index inside ``menu`` or ``cli.pending.options``.
        room: Height in terminal rows occupied by the last rendered frame, used
            to keep scrollback anchored after prints or resizes.
        size: Terminal ``Size`` observed when ``room`` was last valid.
        leaving: Whether Ctrl+C was pressed once on an empty idle prompt.
        buffer: Multi-line prompt input ``Buffer`` with completion callbacks.
        prompt: Input ``Window`` displaying the prompt prefix and placeholder.
        question: Focusable ``Window`` rendering pending questions and choices.
        parts: Pair of ``(live, below)`` containers flanking the spare spacer.
        app: Underlying ``prompt_toolkit.application.Application`` returning a
            restart flag on exit.
    """

    def __init__(
        self,
        cli: CLI,
        history: str | Path | None = None,
        input: Input | None = None,
        output: Output | None = None,
    ) -> None:
        """Initialize buffers, layout containers, key bindings, and ``Application``.

        Args:
            cli: Owning ``CLI`` interface instance.
            history: Optional filesystem path for persistent input history.
            input: Optional ``prompt_toolkit`` input source (for testing).
            output: Optional ``prompt_toolkit`` output sink (for testing).
        """
        self.cli: CLI = cli
        history_path = Path(history).expanduser() if history else None
        if history_path is not None:
            history_path.parent.mkdir(parents=True, exist_ok=True)
        # Current completion suggestions and active cursor row (menu or question).
        self.menu: list[Item] = []
        self.index: int = 0
        # Height of the rendered live frame and the terminal dimensions it matched.
        self.room: int = 0
        self.size: Size | None = None
        self.leaving: bool = False
        self.buffer: Buffer = Buffer(
            multiline=True,
            history=FileHistory(history_path) if history_path is not None else InMemoryHistory(),
            on_text_changed=self._typed,
            on_cursor_position_changed=self._moved,
        )
        self.prompt: Window = Window(
            BufferControl(
                self.buffer,
                input_processors=[
                    ConditionalProcessor(
                        AfterInput(PLACEHOLDER, "class:muted"),
                        Condition(lambda: not self.buffer.text),
                    )
                ],
            ),
            height=Dimension(min=1, max=10),
            wrap_lines=True,
            dont_extend_height=True,
            get_line_prefix=lambda line, wrap: [
                self._mark() if line == wrap == 0 else ("", "  ")
            ],
        )
        self.question: Window = Window(
            FormattedTextControl(
                self._question, focusable=True, key_bindings=self._question_keys(), show_cursor=False
            ),
            dont_extend_height=True,
        )
        self.parts: tuple[ConditionalContainer, HSplit] = self._parts()
        truecolor = os.environ.get("COLORTERM") in ("truecolor", "24bit")
        self.app: Application[bool] = Application(
            layout=Layout(self._layout(), focused_element=self.prompt),
            key_bindings=self._keys(),
            style=theme.PROMPT_TOOLKIT,
            color_depth=ColorDepth.DEPTH_24_BIT if truecolor else None,
            erase_when_done=True,
            after_render=self._measure,
            input=input,
            output=output,
        )
        # Disambiguate bare Escape from Alt/arrow escape sequences quickly.
        self.app.ttimeoutlen = 0.05
        self.app.timeoutlen = 0.2

    async def run(self) -> bool:
        """Run the interactive application until exited.

        Returns:
            ``True`` when the user requested a session restart (for example via
            ``/clear`` or ``/resume``), otherwise ``False``.
        """
        self.leaving = False
        self.room = 0
        self._reset()
        return await self.app.run_async()

    def exit(self, restart: bool = False) -> None:
        """Exit the running ``prompt_toolkit`` application.

        Args:
            restart: Result value returned from ``run`` indicating whether to
                start a fresh session.
        """
        self.app.exit(result=restart)

    def print(self, *renderables: RenderableType) -> None:
        """Print Rich renderables into terminal scrollback above the live region.

        Args:
            *renderables: Ordered Rich renderables printed in sequence.
        """

        def write() -> None:
            """Write captured ANSI output directly to the console stream."""
            console = self.cli.console
            with console.capture() as capture:
                console.print(*renderables, sep="\n")
            text = capture.get()
            console.file.write(text)
            console.file.flush()
            # Shrink the preserved live-region height by the lines just emitted
            # above it so the bottom anchor does not push extra blank rows.
            self.room = max(0, self.room - text.count("\n"))

        run_in_terminal(write)

    def focus(self) -> None:
        """Focus the question picker when a prompt is pending, else the input."""
        self.index = 0
        self.app.layout.focus(self.prompt if self.cli.pending is None else self.question)
        self.app.invalidate()

    def fill(self, text: str) -> None:
        """Replace the input buffer contents with ``text`` and move cursor to end.

        Args:
            text: Text to populate into the prompt buffer.
        """
        self.buffer.text = text
        self.buffer.cursor_position = len(text)

    def transcript(self) -> None:
        """Open the full approval review or conversation transcript in ``less``."""
        pending = self.cli.pending
        review = pending is not None and pending.review
        body = pending.body(None) if review else render.transcript(self.cli.session.messages)
        pager = which("less")
        if pager is None:
            if review:
                self.print(body)
            else:
                self.print(render.notice("the transcript needs the less command", "bad"))
            return
        text = render.to_ansi(body, self.width)
        # Jump to the end (+G) for transcripts, but start at top for tool reviews.
        args = [pager, "-R", *([] if review else ["+G"])]
        run_in_terminal(
            lambda: subprocess.run(args, input=text.encode()), in_executor=True
        )

    # Contents.

    @property
    def width(self) -> int:
        """Return the current terminal width in columns.

        Returns:
            Column count reported by the ``prompt_toolkit`` output device.
        """
        return self.app.output.get_size().columns

    def _reset(self) -> None:
        """Clear the input buffer and dismiss any active completion menu."""
        self.buffer.reset()
        self.menu = []

    def _typed(self, buffer: Buffer) -> None:
        """Reset the exit-confirm guard and refresh completions on text edit.

        Args:
            buffer: Input ``Buffer`` that triggered the change callback.
        """
        self.leaving = False
        self._moved(buffer)

    def _moved(self, buffer: Buffer) -> None:
        """Reset menu selection and recompute suggestions after cursor movement.

        Args:
            buffer: Input ``Buffer`` whose cursor moved.
        """
        self.index = 0
        self.menu = self._suggest()

    def _suggest(self) -> list[Item]:
        """Build slash-command or ``@path`` completion items for current input.

        Returns:
            Ordered list of matching ``Item`` suggestions, or empty if none apply.
        """
        text = self.buffer.text
        if text.startswith("/") and not any(char.isspace() for char in text):
            commands = self.cli.plugin.commands.items()
            return [
                Item(f"/{name} {command.usage}".rstrip(), command.description, f"/{name}")
                for name, command in commands
                if name.startswith(text[1:])
            ]
        word = re.search(r"(?:^|\s)@(\S*)$", self.buffer.document.text_before_cursor)
        return [Item(path, "", f"@{path}") for path in find_paths(word[1])] if word else []

    def _complete(self) -> bool:
        """Check whether the word before cursor already matches the selected path.

        Returns:
            ``True`` when the active token equals the selected non-directory item.
        """
        word = self.buffer.document.text_before_cursor.split()[-1]
        return word == self.menu[self.index].value and not word.endswith("/")

    def _choose(self) -> None:
        """Insert the selected completion item in place of the typed prefix."""
        item = self.menu[self.index]
        if item.value.startswith("@"):
            before = self.buffer.document.text_before_cursor
            self.buffer.delete_before_cursor(len(before) - before.rindex("@"))
            # Keep directory completions open (no trailing space) so deeper paths show.
            self.buffer.insert_text(item.value + ("" if item.value.endswith("/") else " "))
        else:
            self.fill(item.value + (" " if item.label != item.value else ""))

    def _measure(self, app: Application[bool]) -> None:
        """Record the rendered frame height after each draw for spacer sizing.

        Args:
            app: Active ``prompt_toolkit`` application instance.
        """
        screen = app.renderer.last_rendered_screen
        if screen is not None:
            self.room = screen.height

    def _spare(self) -> Dimension:
        """Compute spare spacer rows between live activity and the bottom bar.

        Returns:
            Preferred ``Dimension`` preserving total live height across redraws.
        """
        size = self.app.output.get_size()
        if size != self.size:
            # Reset cached height on terminal resize so layout adapts cleanly.
            self.size, self.room = size, 0
        used = (part.preferred_height(size.columns, size.rows) for part in self.parts)
        return Dimension(preferred=max(0, self.room - sum(d.preferred for d in used)))

    def _shell(self) -> bool:
        """Return whether the prompt currently starts with the shell prefix.

        Returns:
            ``True`` if the input buffer begins with ``SHELL`` (``"!"``).
        """
        return self.buffer.text.startswith(SHELL)

    def _mark(self) -> tuple[str, str]:
        """Return the styled leading glyph tuple for the first prompt line.

        Returns:
            ``(style_class, prefix_text)`` pair for ``prompt_toolkit``.
        """
        if self._shell():
            return ("class:shell", f"{SHELL} ")
        return ("class:prompt", f"{theme.PROMPT} ")

    def _live(self) -> ANSI:
        """Render the clipped live agent activity region as ANSI formatted text.

        Returns:
            ``ANSI`` object capped to fit comfortably above the prompt area.
        """
        rows = self.app.output.get_size().rows
        text = render.to_ansi(render.live(self.cli.live), self.width - 1).rstrip("\n")
        return ANSI("\n".join(text.split("\n")[-max(6, rows - 8) :]))

    def _queue(self) -> StyleAndTextTuples:
        """Render queued follow-up prompts waiting behind the active run.

        Returns:
            Muted ``StyleAndTextTuples`` showing the first line of each queued input.
        """
        return [
            (
                "class:muted",
                "\n".join(
                    f"  {theme.PROMPT} {(t.splitlines() or ['[attachment]'])[0]}"
                    for t in self.cli.queue
                ),
            )
        ]

    def _rule(self) -> StyleAndTextTuples:
        """Render a full-width horizontal divider colored by current input/mode.

        Returns:
            Single-element ``StyleAndTextTuples`` spanning ``self.width`` columns.
        """
        style = "shell" if self._shell() else self.cli.plugin.permission.effective_mode
        return [(f"class:rule.{style}", "─" * self.width)]

    def _footer(self) -> StyleAndTextTuples:
        """Render the left-aligned footer status or permission mode indicator.

        Returns:
            Styled ``StyleAndTextTuples`` for exit confirmation, shell mode, or
            active permission mode.
        """
        if self.leaving:
            return [("class:muted", "  press ctrl+c again to exit")]
        if self._shell():
            return [("class:shell", "  ! shell command"), ("class:muted", " (esc to leave)")]
        mode = self.cli.plugin.permission.effective_mode
        if mode == "ask":
            return [("class:muted", "  ? for shortcuts")]
        return [
            (f"class:mode.{mode}", f"  {MODE_LABELS[mode]}"),
            ("class:muted", " (shift+tab to cycle)"),
        ]

    def _footer_right(self) -> StyleAndTextTuples:
        """Render the right-aligned model name and live context token count.

        Returns:
            Muted ``StyleAndTextTuples`` for the right side of the footer.
        """
        text = render.model_name(self.cli.agent.model)
        if self.cli.context:
            text += f" · context {render.count(self.cli.context)}"
        return [("class:muted", text + "  ")]

    def _rows(self) -> StyleAndTextTuples:
        """Render the shortcut cheatsheet or scrolling completion menu rows.

        Returns:
            Aligned ``StyleAndTextTuples`` for either ``SHORTCUTS`` or ``self.menu``.
        """
        if self.buffer.text == "?":
            rows = [(name, text, False) for name, text in SHORTCUTS]
        else:
            # Keep the highlighted row roughly centered in the visible window.
            first = max(0, min(self.index - MENU_ROWS // 2, len(self.menu) - MENU_ROWS))
            rows = [
                (item.label, item.text, index == self.index)
                for index, item in enumerate(self.menu)
            ][first : first + MENU_ROWS]
        width = max(len(name) for name, _, _ in rows) + 3
        parts: StyleAndTextTuples = []
        for name, text, selected in rows:
            style = "class:choice" if selected else "class:muted"
            parts += [(style, f"  {name:<{width}}"), (style, f"{text}\n")]
        parts[-1] = (parts[-1][0], parts[-1][1].rstrip("\n"))
        return parts

    def _question(self) -> AnyFormattedText:
        """Render the active pending approval request or question picker.

        Returns:
            ``ANSI`` formatted prompt with numbered options, or ``""`` when idle.
        """
        pending = self.cli.pending
        if pending is None:
            return ""
        rows = self.app.output.get_size().rows
        width, limit = max(1, self.width - 1), max(4, rows - 16)
        parts: list[str] = []
        if pending.review:
            parts.append(
                render.to_ansi(Text(" Ctrl+O for full arguments and changes", "muted"), width)
            )
        preview = render.to_ansi(pending.body(limit), width)
        if pending.review:
            preview = "".join(preview.splitlines(keepends=True)[:limit])
        parts.append(preview)
        if pending.question:
            parts.append(f" {pending.question}\n")
        for index, option in enumerate(pending.options):
            # Force each choice onto a single line so up/down height stays constant.
            line = Text(f"{index + 1}. {option}", no_wrap=True, overflow="ellipsis")
            if index == self.index:
                line = Text(f"{theme.PROMPT} ", "mark", no_wrap=True, overflow="ellipsis") + line
                line.stylize("mark")
                parts.append(" " + render.to_ansi(line, self.width - 2))
            else:
                parts.append("   " + render.to_ansi(line, self.width - 4))
        return ANSI("".join(parts).rstrip("\n"))

    def _parts(self) -> tuple[ConditionalContainer, HSplit]:
        """Construct the conditional live region and bottom input/question stack.

        Returns:
            Pair ``(live, below)`` used by ``_layout`` and ``_spare``.
        """

        def when(test: Callable[[], bool], *windows: AnyContainer) -> ConditionalContainer:
            """Wrap ``windows`` in a vertical container shown when ``test`` holds."""
            return ConditionalContainer(HSplit(windows), Condition(test))

        def line(text: AnyFormattedText, **kwargs: Any) -> Window:
            """Create a non-expanding ``Window`` displaying formatted ``text``."""
            return Window(FormattedTextControl(text), dont_extend_height=True, **kwargs)

        cli = self.cli
        menu = Condition(lambda: self.buffer.text == "?" or bool(self.menu))
        rule: dict[str, Any] = {"height": 1, "wrap_lines": False}
        live = when(lambda: cli.live is not None, line(lambda: self._live() if cli.live else ""))
        below = HSplit(
            [
                when(lambda: bool(cli.queue), line(self._queue)),
                when(
                    lambda: cli.pending is not None,
                    line("", height=1),
                    line(self._rule, **rule),
                    self.question,
                ),
                when(
                    lambda: cli.pending is None,
                    line("", height=1),
                    line(self._rule, **rule),
                    self.prompt,
                    line(self._rule, **rule),
                    ConditionalContainer(line(self._rows), menu),
                    ConditionalContainer(
                        VSplit(
                            [
                                line(self._footer, height=1),
                                line(self._footer_right, height=1, align=WindowAlign.RIGHT),
                            ]
                        ),
                        ~menu,
                    ),
                ),
            ]
        )
        return live, below

    def _layout(self) -> HSplit:
        """Assemble the root vertical split with an adaptive middle spacer.

        Returns:
            Root ``HSplit`` placing ``live`` above ``_spare`` and ``below``.
        """
        live, below = self.parts
        return HSplit([live, Window(height=self._spare), below])

    # Keys.

    def _keys(self) -> KeyBindings:
        """Build global and prompt-editing key bindings.

        Returns:
            Configured ``KeyBindings`` instance for the main prompt screen.
        """
        keys = KeyBindings()
        typing = Condition(lambda: self.cli.pending is None)
        choosing = typing & Condition(lambda: bool(self.menu))

        @keys.add("enter", filter=typing)
        def send(event: KeyPressEvent) -> None:
            """Accept a completion, insert an escaped newline, or submit input."""
            if self.menu and self.menu[self.index].value.startswith("/"):
                self.buffer.text = self.menu[self.index].value
            elif self.menu and not self._complete():
                self._choose()
                return
            elif self.buffer.document.text_before_cursor.endswith("\\"):
                self.buffer.delete_before_cursor()
                self.buffer.insert_text("\n")
                return
            text = self.buffer.text.strip()
            if text and text != "?":
                self.buffer.append_to_history()
                self.cli.submit(text)
            self._reset()

        @keys.add("c-j", filter=typing)
        @keys.add("escape", "enter", filter=typing)
        def newline(event: KeyPressEvent) -> None:
            """Insert a literal newline without submitting the prompt."""
            self.buffer.insert_text("\n")

        @keys.add("up", filter=choosing)
        def previous(event: KeyPressEvent) -> None:
            """Move the completion menu selection up, wrapping around."""
            self.index = (self.index - 1) % len(self.menu)

        @keys.add("down", filter=choosing)
        def following(event: KeyPressEvent) -> None:
            """Move the completion menu selection down, wrapping around."""
            self.index = (self.index + 1) % len(self.menu)

        @keys.add("tab", filter=choosing)
        def complete(event: KeyPressEvent) -> None:
            """Apply the currently highlighted completion item."""
            self._choose()

        @keys.add("escape", filter=typing)
        def escape(event: KeyPressEvent) -> None:
            """Dismiss the completion menu, interrupt active work, or clear input."""
            if self.menu:
                self.menu = []
            elif self.cli.working:
                self.cli.interrupt()
            else:
                self._reset()

        @keys.add("c-c", filter=typing)
        def interrupt(event: KeyPressEvent) -> None:
            """Interrupt work, clear input, or arm/confirm Ctrl+C exit."""
            if self.cli.working:
                self.cli.interrupt()
            elif self.buffer.text:
                self._reset()
            elif self.leaving:
                self.exit()
            else:
                self.leaving = True

        @keys.add("c-d", filter=Condition(lambda: not self.buffer.text))
        def leave(event: KeyPressEvent) -> None:
            """Exit the CLI immediately when Ctrl+D is pressed on an empty buffer."""
            self.exit()

        @keys.add("s-tab", filter=typing)
        def cycle(event: KeyPressEvent) -> None:
            """Cycle through tool approval permission modes."""
            self.cli.plugin.permission.cycle()

        @keys.add("c-o")
        def transcript(event: KeyPressEvent) -> None:
            """Open the full transcript or pending approval review pager."""
            self.transcript()

        return keys

    def _question_keys(self) -> KeyBindings:
        """Build key bindings active while ``self.question`` holds focus.

        Returns:
            ``KeyBindings`` handling arrow selection, numeric shortcuts, and cancel.
        """
        keys = KeyBindings()

        @keys.add("up")
        def previous(event: KeyPressEvent) -> None:
            """Move selection to the previous option, wrapping around."""
            self.index = (self.index - 1) % len(self.cli.pending.options)

        @keys.add("down")
        def following(event: KeyPressEvent) -> None:
            """Move selection to the next option, wrapping around."""
            self.index = (self.index + 1) % len(self.cli.pending.options)

        @keys.add("enter")
        def choose(event: KeyPressEvent) -> None:
            """Submit the currently highlighted option index."""
            self.cli.answer(self.index)

        @keys.add("<any>")
        def number(event: KeyPressEvent) -> None:
            """Select a 1-based option directly when a valid digit key is pressed."""
            if event.data.isdecimal() and 0 < int(event.data) <= len(self.cli.pending.options):
                self.cli.answer(int(event.data) - 1)

        @keys.add("escape")
        @keys.add("c-c")
        def leave(event: KeyPressEvent) -> None:
            """Resolve the pending question with its configured escape index."""
            self.cli.answer(self.cli.pending.escape)

        return keys
