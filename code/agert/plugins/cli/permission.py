"""Session permission policy governing which tool calls require approval."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .schema import Mode

if TYPE_CHECKING:
    from collections.abc import Iterable

# Built-in file-modifying tool names auto-approved under ``Mode.EDITS``.
EDITS: frozenset[str] = frozenset({"write_file", "edit_file"})


class Permission:
    """Mutable per-session tool permission state machine.

    Evaluates whether a tool may run without prompting based on explicit
    per-tool ``ask``/``allow`` overrides, the configured ``Mode``, and whether
    file-edit auto-approval was remembered for the current session.

    Attributes:
        mode: Base ``Mode`` configured explicitly by config, command, or cycle.
        initial: Frozen baseline set of tool names allowed on every reset.
        allow: Active set of tool names permitted without asking in this session.
        ask: Active set of tool names forced to ask even under ``Mode.AUTO``.
        session_edits: Whether ``Answer.ALWAYS`` on a file-edit tool elevated an
            ``ASK`` session to effectively allow all ``EDITS`` tools.
    """

    def __init__(self, mode: Mode | str, allow: Iterable[str]) -> None:
        """Initialize the permission policy from base mode and allowed tools.

        Args:
            mode: Initial permission mode (``"ask"``, ``"edits"``, or ``"auto"``).
            allow: Baseline tool names permitted without user approval.
        """
        self.mode: Mode = Mode(mode)
        self.initial: frozenset[str] = frozenset(allow)
        self.allow: set[str] = set()
        self.ask: set[str] = set()
        self.session_edits: bool = False
        self.reset()

    def reset(self) -> None:
        """Forget session overrides while keeping the currently selected mode."""
        self.allow = set(self.initial)
        self.ask = set()
        self.session_edits = False

    @property
    def effective_mode(self) -> Mode:
        """Return the active ``Mode`` accounting for session-wide edit approval.

        Returns:
            ``Mode.EDITS`` when base ``mode`` is ``Mode.ASK`` and
            ``session_edits`` is enabled, otherwise ``self.mode``.
        """
        if self.mode is Mode.ASK and self.session_edits:
            return Mode.EDITS
        return self.mode

    def allows(self, name: str) -> bool:
        """Determine whether tool ``name`` may execute without prompting.

        Args:
            name: Registered tool name to evaluate.

        Returns:
            ``True`` if the tool can run automatically, ``False`` if user
            confirmation is required.
        """
        # Explicit per-tool ask overrides even AUTO mode and allow lists.
        if name in self.ask:
            return False
        mode = self.effective_mode
        if mode is Mode.AUTO or name in self.allow:
            return True
        return mode is Mode.EDITS and name in EDITS

    def allow_tool(self, name: str) -> None:
        """Permit tool ``name`` without asking for the rest of the session.

        Args:
            name: Tool name to add to ``allow`` and remove from ``ask``.
        """
        self.ask.discard(name)
        self.allow.add(name)

    def ask_for_tool(self, name: str) -> None:
        """Require user approval before running tool ``name``.

        Args:
            name: Tool name to add to ``ask`` and remove from ``allow``.
        """
        self.allow.discard(name)
        self.ask.add(name)

    def remember(self, name: str) -> None:
        """Stop asking for ``name``; for any file-edit tool, allow all edits.

        Args:
            name: Tool name approved with ``Answer.ALWAYS``.
        """
        if name in EDITS:
            # Approving one edit tool grants session-wide edit permission.
            self.ask.difference_update(EDITS)
            self.session_edits = True
        else:
            self.allow_tool(name)

    def set_mode(self, mode: Mode | str) -> None:
        """Switch to ``mode`` and clear any temporary edit elevation.

        Args:
            mode: Target ``Mode`` value or string name.
        """
        self.mode = Mode(mode)
        self.session_edits = False

    def cycle(self) -> None:
        """Advance to the next ``Mode`` in declaration order from ``effective_mode``."""
        modes = list(Mode)
        self.set_mode(modes[(modes.index(self.effective_mode) + 1) % len(modes)])
