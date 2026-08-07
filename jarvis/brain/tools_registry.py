from typing import Callable


class ToolsRegistry:
    def __init__(self):
        self._tools: dict[str, dict] = {}

    def register(self, tool_def: dict, handler: Callable) -> None:
        name = tool_def["name"]
        if name in self._tools:
            raise ValueError(f"Tool '{name}' already registered")
        self._tools[name] = {"definition": tool_def, "handler": handler}

    def get_definitions(self) -> list[dict]:
        return [t["definition"] for t in self._tools.values()]

    def get_handler(self, tool_name: str) -> Callable:
        if tool_name not in self._tools:
            raise KeyError(f"Tool '{tool_name}' not found")
        return self._tools[tool_name]["handler"]

    def has_tool(self, tool_name: str) -> bool:
        return tool_name in self._tools
