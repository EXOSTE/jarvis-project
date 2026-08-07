import asyncio
import inspect
from collections import defaultdict
from typing import Any, Callable


class EventBus:
    def __init__(self):
        self._subscribers: dict[str, list[Callable]] = defaultdict(list)
        self._loop: asyncio.AbstractEventLoop | None = None

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def subscribe(self, event: str, callback: Callable) -> None:
        self._subscribers[event].append(callback)

    async def publish(self, event: str, data: Any = None) -> None:
        for callback in self._subscribers[event]:
            if inspect.iscoroutinefunction(callback):
                await callback(data)
            else:
                callback(data)

    def publish_threadsafe(self, event: str, data: Any = None) -> None:
        asyncio.run_coroutine_threadsafe(self.publish(event, data), self._loop)
