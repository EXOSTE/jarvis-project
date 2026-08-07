import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock


def make_stream(*sentences, tool_calls=None):
    """Return an async generator that yields the given sentences then optionally tool_calls dict."""
    async def _gen(_text):
        for s in sentences:
            yield s
        if tool_calls is not None:
            yield {"tool_calls": tool_calls}
    return _gen


@pytest.mark.asyncio
async def test_engine_executes_tool_then_returns_final_response():
    from engine import Engine
    from bus import EventBus

    loop = asyncio.get_running_loop()
    bus = EventBus()
    bus.set_loop(loop)

    claude = MagicMock()
    claude.send_stream = make_stream(
        tool_calls=[{"name": "get_datetime", "input": {}, "id": "tc1"}]
    )
    claude.send_with_tool_result = AsyncMock(return_value=("Il est 14h00.", []))
    claude.registry.get_handler = MagicMock(
        return_value=AsyncMock(return_value="14:00:00")
    )

    memory = MagicMock()
    memory.save_message = MagicMock()
    memory.count_messages = MagicMock(return_value=5)

    responses = []
    async def _capture(text): responses.append(text)
    bus.subscribe("jarvis_response", _capture)

    engine = Engine(bus, claude, memory)
    await engine.start()
    await engine._handle_input("Quelle heure est-il ?")

    assert claude.send_with_tool_result.called
    assert responses == ["Il est 14h00."]

@pytest.mark.asyncio
async def test_engine_stops_after_max_tool_turns():
    """Never loops more than 5 times even if model keeps returning tool calls."""
    from engine import Engine
    from bus import EventBus

    loop = asyncio.get_running_loop()
    bus = EventBus()
    bus.set_loop(loop)

    claude = MagicMock()
    claude.send_stream = make_stream(
        tool_calls=[{"name": "get_datetime", "input": {}, "id": "tc1"}]
    )
    # Always returns another tool call (infinite loop scenario)
    claude.send_with_tool_result = AsyncMock(return_value=(
        "", [{"name": "get_datetime", "input": {}, "id": "tc2"}]
    ))
    claude.registry.get_handler = MagicMock(
        return_value=AsyncMock(return_value="now")
    )

    memory = MagicMock()
    memory.save_message = MagicMock()
    memory.count_messages = MagicMock(return_value=5)

    engine = Engine(bus, claude, memory)
    await engine.start()
    await engine._handle_input("test")

    # 5 iterations max
    assert claude.send_with_tool_result.call_count == 5
