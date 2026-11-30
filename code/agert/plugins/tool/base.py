"""Abstract contract for tools exposed to an agent session.

Defines ``Tool``, which supplies an OpenAI function-calling JSON Schema via
``schema`` and executes model-requested tool calls via ``execute``.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from agert.core.session.base import Session

    from .schema import ToolResult


class Tool(ABC):
    """Abstract base class for callable tools registered on a ``Session``.

    Attributes:
        name: Unique tool identifier advertised to the model.
        description: Natural-language summary describing when and how to use
            the tool.
        parameters: JSON Schema ``object`` describing accepted tool arguments.
    """

    name: str = ""
    description: str = ""
    parameters: dict[str, Any] = {"type": "object", "properties": {}}

    def schema(self) -> dict[str, Any]:
        """Serialize the tool definition in OpenAI function-calling format.

        Returns:
            Dictionary with ``"type": "function"`` and the nested ``"function"``
            object containing ``name``, ``description``, and ``parameters``.
        """
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }

    @abstractmethod
    async def execute(self, args: dict[str, Any], session: Session) -> ToolResult:
        """Execute the tool with parsed arguments inside ``session``.

        Args:
            args: Parsed JSON argument mapping matching ``parameters``.
            session: Active ``Session`` providing access to shared resources
                such as ``"sandbox"``.

        Returns:
            ``ToolResult`` containing output content blocks and error flag.
        """
        ...
