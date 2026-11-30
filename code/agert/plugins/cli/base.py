"""Abstract contracts for session followers, interactive terminals, and commands.

Defines ``Follower`` (read/approval observer used by SDK clients and UIs),
``Terminal`` (rich interactive frontend consumed by slash commands), and
``Command`` (base class for ``/command`` handlers registered in ``COMMANDS``).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Coroutine, Sequence
from typing import TYPE_CHECKING, Any, TypeVar

from .schema import Answer, Approval, Share

if TYPE_CHECKING:
    from agert.configs.cli import CLIConfig
    from agert.configs.web import WebConfig
    from agert.core.loop.base import Loop
    from agert.core.message import ToolCallBlock, ToolResultBlock
    from agert.core.model.schema import ModelResponse
    from agert.core.session.base import Session
    from agert.plugins.cli.plugin import CLIPlugin

_T = TypeVar("_T")


class Follower(ABC):
    """Observer contract that follows a session and approves its tool calls.

    Receives lifecycle notifications for the main session via ``TerminalHook``;
    nested subagent sessions only emit ``child_called`` and ``ask``.
    """

    @abstractmethod
    async def ask(self, approval: Approval) -> Answer:
        """Request user or programmatic approval for a pending tool call.

        Args:
            approval: Tool name, arguments, and active session context.

        Returns:
            Decision indicating whether to run once, remember, or decline.
        """
        ...

    @abstractmethod
    def model_called(self) -> None:
        """Notify the follower that a new model generation call is starting."""
        ...

    @abstractmethod
    def model_wrote(self, text: str) -> None:
        """Receive the next streamed chunk of visible assistant text.

        Args:
            text: Incremental plain-text or Markdown fragment from the model.
        """

    def model_thought(self, text: str) -> None:
        """Receive the next streamed chunk of model reasoning text, if exposed.

        Concrete subclasses may leave this as a no-op when thinking traces are
        not rendered incrementally.

        Args:
            text: Incremental reasoning/thinking fragment from the model.
        """

    @abstractmethod
    def model_replied(self, response: ModelResponse) -> None:
        """Notify the follower that the model finished replying for this step.

        Args:
            response: Completed model response with message, usage, and stop
                reason.
        """
        ...

    @abstractmethod
    async def tool_called(self, call: ToolCallBlock, session: Session) -> None:
        """Notify the follower immediately before a main-session tool executes.

        Args:
            call: Tool invocation block emitted by the assistant.
            session: Active main ``Session`` executing the tool call.
        """
        ...

    @abstractmethod
    def tool_returned(self, result: ToolResultBlock) -> None:
        """Notify the follower after a main-session tool call completes.

        Args:
            result: Final tool result block (possibly rewritten by hooks).
        """
        ...

    @abstractmethod
    def child_called(self, call: ToolCallBlock) -> None:
        """Notify the follower that a nested subagent invoked a tool.

        Args:
            call: Tool invocation block emitted inside a subagent session.
        """


class Terminal(Follower):
    """Interactive frontend contract extending ``Follower`` for UIs and commands.

    Exposes output rendering primitives, interactive prompt controls, model
    reconfiguration, and session lifecycle actions to slash ``Command`` handlers.

    Attributes:
        session: Currently open main ``Session``, or ``None`` before opening.
        config: Active interface configuration (``CLIConfig`` or ``WebConfig``),
            or ``None`` before initialization.
        context: Input token count reported by the most recent model call.
        shortcuts: Sequence of ``(key_binding, description)`` pairs displayed by
            ``/help``.
    """

    # The main session.
    session: Session | None = None
    # The interface config (``CLIConfig`` or ``WebConfig``) in use.
    config: CLIConfig | WebConfig | None = None
    # Input tokens of the last model call.
    context: int = 0
    # Rows of a key and what it does.
    shortcuts: tuple[tuple[str, str], ...] = ()

    @abstractmethod
    def say(self, text: str, error: bool = False) -> None:
        """Display a single status or diagnostic message line to the user.

        Args:
            text: Message text to display.
            error: Whether to style the message as an error notice.
        """

    @abstractmethod
    def show(self, rows: Sequence[tuple[str, str]]) -> None:
        """Display a two-column table of labeled entries.

        Args:
            rows: Sequence of ``(label, value)`` string pairs to render.
        """

    @abstractmethod
    def chart(self, shares: Sequence[Share], free: int | None = None) -> None:
        """Display a token-usage breakdown chart across context categories.

        Args:
            shares: Ordered ``Share`` segments comprising the current context.
            free: Optional estimated remaining token capacity before compaction
                or budget limits, or ``None`` when unbounded.
        """

    @abstractmethod
    def code(self, text: str, language: str) -> None:
        """Display a syntax-highlighted code or diff block.

        Args:
            text: Source, JSON, or diff content to render.
            language: Language identifier (for example ``"json"`` or ``"diff"``).
        """
        ...

    @abstractmethod
    async def choose(self, title: str, options: Sequence[str]) -> int | None:
        """Prompt the user to select one option from a list.

        Args:
            title: Prompt question shown above the selectable choices.
            options: Ordered option labels presented to the user.

        Returns:
            Zero-based index of the chosen option, or ``None`` if cancelled.
        """

    @abstractmethod
    async def follow(self, phase: str, work: Coroutine[Any, Any, _T]) -> _T | None:
        """Await background coroutine ``work`` while displaying ``phase``.

        Args:
            phase: Short status label shown in the live indicator while waiting.
            work: Coroutine executed as an interruptible task.

        Returns:
            Result produced by ``work``, or ``None`` if the user interrupted it.
        """

    @abstractmethod
    async def prompt(self, text: str, loop: Loop | None = None) -> None:
        """Submit a user prompt through the interface, optionally overriding ``loop``.

        Args:
            text: User prompt text to record and execute.
            loop: Custom ``Loop`` strategy to run for this prompt instead of the
                agent's default loop, or ``None`` to use the default.
        """

    @abstractmethod
    def fill(self, text: str) -> None:
        """Populate the user's input buffer with ``text``.

        Args:
            text: Draft text placed into the input field for editing.
        """

    @abstractmethod
    def use_model(self, **fields: Any) -> None:
        """Rebuild the agent's model with updated configuration ``fields``.

        Args:
            **fields: Model configuration overrides (such as ``model``,
                ``effort``, or ``thinking``) merged into the active config.
        """

    @abstractmethod
    def exit(self, restart: bool = False) -> None:
        """Leave the active session, optionally starting a fresh one.

        Args:
            restart: Whether to immediately open a new session after exiting.
        """


class Command(ABC):
    """Abstract base class for slash commands registered in ``COMMANDS``.

    Each subclass's registration key in ``agert.core.registry.COMMANDS`` defines
    its ``/<name>`` invocation name.

    Attributes:
        description: Single-line summary shown in ``/help`` output.
        usage: Argument synopsis (such as ``"[name]"``) appended after the
            command name in help and usage messages.
        idle: Whether the command must wait until the agent is idle before
            running (required for commands that mutate history or model config).
    """

    # One line for the list of commands.
    description: str = ""
    # The arguments, as in "[name]".
    usage: str = ""
    # Whether it waits until the agent is idle, as when it changes the history.
    idle: bool = False

    @abstractmethod
    async def run(self, plugin: CLIPlugin, args: str) -> None:
        """Execute the slash command against the attached terminal and session.

        Args:
            plugin: Owning ``CLIPlugin`` holding ``terminal`` and ``permission``.
            args: Stripped trailing argument text following the command name.
        """
