import asyncio
import threading
import pytest
from bus import EventBus


@pytest.fixture
def bus():
    return EventBus()


async def test_sync_subscriber_receives_event(bus):
    received = []
    bus.subscribe("ev", lambda data: received.append(data))
    await bus.publish("ev", "hello")
    assert received == ["hello"]


async def test_async_subscriber_receives_event(bus):
    received = []

    async def handler(data):
        received.append(data)

    bus.subscribe("ev", handler)
    await bus.publish("ev", 42)
    assert received == [42]


async def test_multiple_subscribers_all_called(bus):
    results = []
    bus.subscribe("ev", lambda d: results.append(f"a:{d}"))
    bus.subscribe("ev", lambda d: results.append(f"b:{d}"))
    await bus.publish("ev", "x")
    assert "a:x" in results
    assert "b:x" in results


async def test_no_subscribers_no_error(bus):
    await bus.publish("no_one", "data")  # must not raise


async def test_publish_threadsafe(bus):
    loop = asyncio.get_running_loop()
    bus.set_loop(loop)
    received = []
    bus.subscribe("safe_ev", lambda d: received.append(d))

    def publish_from_thread():
        bus.publish_threadsafe("safe_ev", "from_thread")

    t = threading.Thread(target=publish_from_thread)
    t.start()
    t.join()
    await asyncio.sleep(0.05)
    assert received == ["from_thread"]
