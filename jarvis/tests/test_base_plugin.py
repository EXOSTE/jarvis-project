import pytest
from brain.tools_registry import ToolsRegistry
from bus import EventBus
from plugins.base import BasePlugin


class EchoPlugin(BasePlugin):
    name = "echo"
    description = "Echoes input back"

    def get_tools(self) -> list[dict]:
        return [
            {
                "name": "echo",
                "description": "Echo the message",
                "input_schema": {
                    "type": "object",
                    "properties": {"message": {"type": "string"}},
                    "required": ["message"],
                },
            }
        ]

    async def handle_tool_call(self, tool_name: str, args: dict) -> str:
        return args["message"]


def test_plugin_registers_tools_in_registry():
    plugin = EchoPlugin()
    registry = ToolsRegistry()
    bus = EventBus()
    plugin.setup(bus, registry)
    assert registry.has_tool("echo")


async def test_plugin_handler_executes_correctly():
    plugin = EchoPlugin()
    registry = ToolsRegistry()
    bus = EventBus()
    plugin.setup(bus, registry)
    handler = registry.get_handler("echo")
    result = await handler({"message": "hello world"})
    assert result == "hello world"


def test_plugin_get_tools_returns_definitions():
    plugin = EchoPlugin()
    tools = plugin.get_tools()
    assert len(tools) == 1
    assert tools[0]["name"] == "echo"
