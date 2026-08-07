from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from bus import EventBus
    from brain.tools_registry import ToolsRegistry


class BasePlugin(ABC):
    name: str
    description: str

    @abstractmethod
    def get_tools(self) -> list[dict]:
        ...

    @abstractmethod
    async def handle_tool_call(self, tool_name: str, args: dict) -> str:
        ...

    def setup(self, bus: "EventBus", registry: "ToolsRegistry") -> None:
        for tool_def in self.get_tools():
            tool_name = tool_def["name"]
            registry.register(
                tool_def,
                lambda args, tn=tool_name: self.handle_tool_call(tn, args),
            )
