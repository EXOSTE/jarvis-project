import pytest
from brain.tools_registry import ToolsRegistry

SAMPLE_TOOL = {
    "name": "my_tool",
    "description": "does stuff",
    "input_schema": {"type": "object", "properties": {}},
}


@pytest.fixture
def registry():
    return ToolsRegistry()


def test_register_and_get_handler(registry):
    handler = lambda args: "result"
    registry.register(SAMPLE_TOOL, handler)
    assert registry.get_handler("my_tool") is handler


def test_get_definitions_returns_list(registry):
    registry.register(SAMPLE_TOOL, lambda args: "x")
    defs = registry.get_definitions()
    assert len(defs) == 1
    assert defs[0]["name"] == "my_tool"


def test_duplicate_name_raises(registry):
    registry.register(SAMPLE_TOOL, lambda args: "x")
    with pytest.raises(ValueError, match="already registered"):
        registry.register(SAMPLE_TOOL, lambda args: "y")


def test_unknown_tool_raises_key_error(registry):
    with pytest.raises(KeyError):
        registry.get_handler("unknown")


def test_has_tool(registry):
    registry.register(SAMPLE_TOOL, lambda args: "x")
    assert registry.has_tool("my_tool") is True
    assert registry.has_tool("nope") is False


def test_empty_registry_returns_empty_definitions(registry):
    assert registry.get_definitions() == []
