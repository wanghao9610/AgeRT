"""Slash commands for inspecting and configuring model behavior and planning."""

from __future__ import annotations

from typing import TYPE_CHECKING

from agert.core.loop import Loop, PlanLoop, ReactLoop
from agert.core.message import Message
from agert.core.registry import COMMANDS
from agert.plugins.cli.base import Command

if TYPE_CHECKING:
    from agert.core.session.base import Session
    from agert.plugins.cli.base import Terminal
    from agert.plugins.cli.plugin import CLIPlugin

_PLAN: str = (
    "Make a short plan for the request above: the steps, the files involved, and how to "
    "check the result. Reply with the plan in plain text only; no tools are available "
    "in this step."
)
_GO: str = "Carry out the plan."


class ConfirmedPlan(Loop):
    """Execution loop that drafts a tool-free plan and executes on confirmation.

    If the user confirms the plan, an explicit user agreement message is added
    to session history so the model proceeds rather than waiting after its own
    plan.

    Attributes:
        terminal: Interactive ``Terminal`` used to ask for plan confirmation.
        loop: Underlying ``Loop`` executed after the user approves the plan.
    """

    def __init__(self, terminal: Terminal, loop: Loop) -> None:
        """Initialize the confirmation-gated planning loop.

        Args:
            terminal: Active ``Terminal`` presenting the confirmation prompt.
            loop: Agent's standard ``Loop`` invoked once the plan is approved.
        """
        self.terminal: Terminal = terminal
        self.loop: Loop = loop

    async def run(self, session: Session) -> Message:
        """Draft a plan without tools, ask the user, and run ``loop`` if approved.

        Args:
            session: Opened ``Session`` whose latest message describes the task.

        Returns:
            Either the plan message (if declined or cancelled) or the final
            assistant ``Message`` returned by ``self.loop``.
        """
        result = await session.step(instruction=_PLAN, tools=False)
        options = ["Yes", "No, and say what to change (esc)"]
        if await self.terminal.choose("Carry out this plan?", options) != 0:
            return result.message
        # Record explicit approval in history so the model starts acting instead
        # of stopping again after generating its own plan.
        session.add(Message.of("user", _GO))
        return await self.loop.run(session)


@COMMANDS.register("model")
class ModelCommand(Command):
    """Show the active model name or switch to another model on the endpoint.

    Attributes:
        description: One-line summary shown in ``/help``.
        usage: Optional model name argument synopsis.
        idle: Must wait until idle before rebuilding the agent's model.
    """

    description: str = "Show the model, or switch to another model on the endpoint"
    usage: str = "[name]"
    idle: bool = True

    async def run(self, plugin: CLIPlugin, args: str) -> None:
        """Display the current model or reconfigure ``model`` to ``args``.

        Args:
            plugin: Owning ``CLIPlugin`` with an attached ``terminal``.
            args: Optional target model identifier.
        """
        if args:
            plugin.terminal.use_model(model=args)
        model = plugin.terminal.session.model
        plugin.terminal.say(f"model: {getattr(model, 'model', type(model).__name__)}")


@COMMANDS.register("effort")
class EffortCommand(Command):
    """Show or update the model's configured reasoning effort level.

    Attributes:
        description: One-line summary shown in ``/help``.
        usage: Optional reasoning effort argument synopsis.
        idle: Must wait until idle before rebuilding the agent's model.
    """

    description: str = "Show or set how much the model reasons"
    usage: str = "[level]"
    idle: bool = True

    async def run(self, plugin: CLIPlugin, args: str) -> None:
        """Display the current reasoning effort or apply ``args`` to the model.

        Args:
            plugin: Owning ``CLIPlugin`` with an attached ``terminal``.
            args: Optional reasoning effort level (for example ``"low"`` or
                ``"high"``).
        """
        terminal = plugin.terminal
        if args:
            terminal.use_model(effort=args)
        effort = getattr(terminal.session.model, "effort", None)
        if effort is None and terminal.config is not None:
            model_cfg = terminal.config.agent.model
            effort = (
                model_cfg.get("effort")
                if isinstance(model_cfg, dict)
                else getattr(model_cfg, "effort", None)
            )
        terminal.say(f"effort: {effort or 'the default of the server'}")


@COMMANDS.register("think")
class ThinkCommand(Command):
    """Show or toggle whether the model emits explicit thinking traces.

    Attributes:
        description: One-line summary shown in ``/help``.
        usage: Optional ``on``/``off`` argument synopsis.
        idle: Must wait until idle before rebuilding the agent's model.
    """

    description: str = "Show or set whether the model thinks first"
    usage: str = "[on|off]"
    idle: bool = True

    async def run(self, plugin: CLIPlugin, args: str) -> None:
        """Display the current thinking setting or set ``thinking`` to on/off.

        Args:
            plugin: Owning ``CLIPlugin`` with an attached ``terminal``.
            args: Empty string to inspect, or ``"on"`` / ``"off"`` to toggle.
        """
        if args not in ("", "on", "off"):
            plugin.terminal.say("usage: /think [on|off]", error=True)
            return
        if args:
            plugin.terminal.use_model(thinking=args == "on")
        thinking = getattr(plugin.terminal.session.model, "thinking", None)
        state = "the default of the server" if thinking is None else "on" if thinking else "off"
        plugin.terminal.say(f"thinking: {state}")


@COMMANDS.register("plan")
class PlanCommand(Command):
    """Draft a plan for a task and execute it only after user confirmation.

    Attributes:
        description: One-line summary shown in ``/help``.
        usage: Required task description synopsis.
        idle: Must wait until idle before running a prompted planning loop.
    """

    description: str = "Make a plan for a task, and act once you agree to it"
    usage: str = "<task>"
    idle: bool = True

    async def run(self, plugin: CLIPlugin, args: str) -> None:
        """Submit ``args`` using a ``ConfirmedPlan`` wrapper around the agent loop.

        Args:
            plugin: Owning ``CLIPlugin`` with an attached ``terminal``.
            args: Task prompt to plan and optionally carry out.
        """
        if not args:
            plugin.terminal.say("usage: /plan <task>", error=True)
            return
        terminal = plugin.terminal
        inner = (
            ReactLoop()
            if isinstance(terminal.session.agent.loop, PlanLoop)
            else terminal.session.agent.loop
        )
        loop = ConfirmedPlan(terminal, inner)
        await terminal.prompt(args, loop)
