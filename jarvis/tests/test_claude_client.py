import json
import os
import tempfile
import pytest
from unittest.mock import MagicMock, patch
from brain.claude_client import ClaudeClient
from brain.memory import Memory
from brain.tools_registry import ToolsRegistry


@pytest.fixture
def memory():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        path = f.name
    mem = Memory(path)
    yield mem
    try:
        os.unlink(path)
    except PermissionError:
        pass


@pytest.fixture
def registry():
    return ToolsRegistry()


@pytest.fixture
def client(memory, registry):
    return ClaudeClient(
        model="llama-3.3-70b-versatile",
        max_tokens=1024,
        memory=memory,
        registry=registry,
        api_key="fake-key",
    )


def _make_response(content: str = "", tool_calls=None):
    msg = MagicMock()
    msg.content = content
    msg.tool_calls = tool_calls
    choice = MagicMock()
    choice.message = msg
    resp = MagicMock()
    resp.choices = [choice]
    return resp


def _make_tool_call(name: str, arguments: dict, tool_id: str):
    tc = MagicMock()
    tc.id = tool_id
    tc.function.name = name
    tc.function.arguments = json.dumps(arguments)
    return tc


async def test_send_returns_text(client):
    with patch.object(client.client.chat.completions, "create",
                      return_value=_make_response("Hello.")):
        text, tool_calls = await client.send("hi")
    assert text == "Hello."
    assert tool_calls == []


async def test_send_returns_tool_calls(client, registry):
    registry.register(
        {"name": "get_weather", "description": "weather", "input_schema": {"type": "object", "properties": {}}},
        lambda args: "sunny",
    )
    with patch.object(client.client.chat.completions, "create",
                      return_value=_make_response("", [_make_tool_call("get_weather", {"city": "Paris"}, "tid1")])):
        text, tool_calls = await client.send("weather in Paris?")
    assert text == ""
    assert len(tool_calls) == 1
    assert tool_calls[0] == {"name": "get_weather", "input": {"city": "Paris"}, "id": "tid1"}


async def test_send_with_tool_result_returns_text(client):
    tool_calls = [{"name": "get_weather", "input": {"city": "Paris"}, "id": "tid1"}]
    tool_results = [{"tool_use_id": "tid1", "content": "sunny"}]
    with patch.object(client.client.chat.completions, "create",
                      return_value=_make_response("It is sunny in Paris.")):
        text, new_tool_calls = await client.send_with_tool_result("weather?", tool_calls, tool_results)
    assert text == "It is sunny in Paris."
    assert new_tool_calls == []


async def test_memory_context_injected_in_system_message(client, memory):
    memory.save_fact("user", "name", "Elone")
    with patch.object(client.client.chat.completions, "create",
                      return_value=_make_response("Hi.")) as mock_create:
        await client.send("hello")
    messages = mock_create.call_args[1]["messages"]
    system_content = messages[0]["content"]
    assert messages[0]["role"] == "system"
    assert "Elone" in system_content


async def test_tool_definitions_converted_to_openai_format(client, registry):
    registry.register(
        {"name": "my_tool", "description": "does stuff", "input_schema": {"type": "object", "properties": {}}},
        lambda args: "ok",
    )
    with patch.object(client.client.chat.completions, "create",
                      return_value=_make_response("ok")) as mock_create:
        await client.send("use tool")
    tools = mock_create.call_args[1]["tools"]
    assert tools[0]["type"] == "function"
    assert tools[0]["function"]["name"] == "my_tool"
    assert "parameters" in tools[0]["function"]
