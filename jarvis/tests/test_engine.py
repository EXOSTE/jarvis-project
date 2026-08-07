import asyncio
import os
import tempfile
import pytest
from unittest.mock import AsyncMock, MagicMock
from engine import Engine
from bus import EventBus
from brain.memory import Memory
from brain.tools_registry import ToolsRegistry


def make_stream(*sentences, tool_calls=None):
    """Return an async generator that yields the given sentences then optionally tool_calls dict."""
    async def _gen(_text):
        for s in sentences:
            yield s
        if tool_calls is not None:
            yield {"tool_calls": tool_calls}
    return _gen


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
def claude(registry):
    c = MagicMock()
    c.registry = registry
    c.send_stream = make_stream("Hello, I am Jarvis.")
    c.send_with_tool_result = AsyncMock(return_value=("After tool.", []))
    return c


@pytest.fixture
async def bus():
    loop = asyncio.get_running_loop()
    b = EventBus()
    b.set_loop(loop)
    return b


@pytest.fixture
def engine(bus, claude, memory):
    return Engine(bus, claude, memory)


async def test_engine_publishes_response(bus, engine):
    await engine.start()
    responses = []
    bus.subscribe("jarvis_response", lambda d: responses.append(d))
    await bus.publish("user_input", "hello jarvis")
    assert responses == ["Hello, I am Jarvis."]


async def test_engine_saves_messages_to_memory(bus, engine, memory):
    await engine.start()
    await bus.publish("user_input", "test message")
    summary = memory.get_context_summary()
    assert "test message" in summary
    assert "Hello, I am Jarvis." in summary


async def test_engine_emits_state_transitions(bus, engine):
    await engine.start()
    states = []
    bus.subscribe("state_change", lambda s: states.append(s))
    await bus.publish("user_input", "hello")
    assert "thinking" in states
    assert "idle" in states


async def test_engine_handles_tool_call(bus, engine, registry):
    handler = AsyncMock(return_value="tool output")
    registry.register(
        {"name": "test_tool", "description": "t", "input_schema": {"type": "object", "properties": {}}},
        handler,
    )
    engine.claude.send_stream = make_stream(
        tool_calls=[{"name": "test_tool", "input": {"x": 1}, "id": "id1"}]
    )
    engine.claude.send_with_tool_result = AsyncMock(return_value=("After tool.", []))

    await engine.start()
    responses = []
    bus.subscribe("jarvis_response", lambda d: responses.append(d))
    await bus.publish("user_input", "use the tool")

    handler.assert_called_once_with({"x": 1})
    assert responses == ["After tool."]


async def test_engine_handles_claude_error(bus, engine):
    async def _error_stream(_text):
        raise Exception("API down")
        yield  # make it a generator

    engine.claude.send_stream = _error_stream
    await engine.start()
    responses = []
    bus.subscribe("jarvis_response", lambda d: responses.append(d))
    await bus.publish("user_input", "hello")
    assert responses == ["Désolé Monsieur, une erreur est survenue."]


async def test_engine_ignores_empty_input(bus, engine):
    called = []

    async def _track_stream(text):
        called.append(text)
        return
        yield  # make it a generator

    engine.claude.send_stream = _track_stream
    await engine.start()
    await bus.publish("user_input", "")
    await bus.publish("user_input", "   ")
    assert called == []
