# Jarvis Phase 1 — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the Jarvis Phase 1 core — event bus, Claude brain, voice I/O, and desktop UI (tray + main window).

**Architecture:** Central asyncio engine orchestrates all components via a pub/sub event bus. Each component subscribes to events it cares about; none import each other directly. Claude tool use is wired through a plugin registry for easy extension in Phase 2+.

**Tech Stack:** Python 3.11+, anthropic SDK, openai-whisper, pvporcupine, edge-tts, pygame, customtkinter, pystray, pytest + pytest-asyncio

---

## File Map

| File | Responsibility |
|------|---------------|
| `jarvis/bus.py` | Async pub/sub event bus, thread-safe publish |
| `jarvis/brain/tools_registry.py` | Registry of Claude tools declared by plugins |
| `jarvis/brain/memory.py` | SQLite persistent memory (conversations + facts) |
| `jarvis/brain/claude_client.py` | Claude API calls with tool use loop + prompt caching |
| `jarvis/plugins/base.py` | Abstract BasePlugin class |
| `jarvis/engine.py` | Central asyncio loop: receives input, calls Claude, dispatches tools |
| `jarvis/voice/listener.py` | Wake word detection + Whisper transcription |
| `jarvis/voice/speaker.py` | edge-tts synthesis + pygame playback |
| `jarvis/ui/tray.py` | System tray icon with state colors |
| `jarvis/ui/main_window.py` | CustomTkinter chat window |
| `jarvis/main.py` | Entry point, wires all components |
| `jarvis/config.yaml` | Runtime configuration |
| `jarvis/tests/` | Unit + integration tests |

---

## Task 1: Project Scaffold

**Files:**
- Create: `jarvis/` (project root)
- Create: `jarvis/requirements.txt`
- Create: `jarvis/config.yaml`
- Create: `jarvis/.env.example`
- Create: `jarvis/pytest.ini`
- Create: `jarvis/brain/__init__.py`, `jarvis/voice/__init__.py`, `jarvis/plugins/__init__.py`, `jarvis/ui/__init__.py`, `jarvis/tests/__init__.py`

- [ ] **Step 1: Create directory structure**

```bash
mkdir -p jarvis/brain jarvis/voice jarvis/plugins jarvis/ui jarvis/tests
touch jarvis/brain/__init__.py jarvis/voice/__init__.py jarvis/plugins/__init__.py jarvis/ui/__init__.py jarvis/tests/__init__.py
```

- [ ] **Step 2: Create `jarvis/requirements.txt`**

```
anthropic>=0.49.0
openai-whisper
pvporcupine
pyaudio
edge-tts
pygame
customtkinter
pystray
Pillow
python-dotenv
pyyaml
numpy
pytest
pytest-asyncio
```

- [ ] **Step 3: Create `jarvis/config.yaml`**

```yaml
claude:
  model: claude-sonnet-4-6
  max_tokens: 1024

voice:
  wake_word: "hey jarvis"
  whisper_model: base
  tts_voice: en-US-GuyNeural
  language: fr

memory:
  db_path: jarvis_memory.db
  context_messages: 20
```

- [ ] **Step 4: Create `jarvis/.env.example`**

```
ANTHROPIC_API_KEY=your_key_here
PICOVOICE_ACCESS_KEY=your_key_here
```

- [ ] **Step 5: Create `jarvis/pytest.ini`**

```ini
[pytest]
asyncio_mode = auto
testpaths = tests
```

- [ ] **Step 6: Install dependencies**

```bash
cd jarvis
pip install -r requirements.txt
```

Expected: all packages install without error.

- [ ] **Step 7: Commit**

```bash
git add jarvis/
git commit -m "feat: scaffold jarvis project structure"
```

---

## Task 2: EventBus

**Files:**
- Create: `jarvis/bus.py`
- Create: `jarvis/tests/test_bus.py`

- [ ] **Step 1: Write the failing tests**

Create `jarvis/tests/test_bus.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd jarvis && pytest tests/test_bus.py -v
```

Expected: `ImportError: No module named 'bus'`

- [ ] **Step 3: Implement `jarvis/bus.py`**

```python
import asyncio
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
            if asyncio.iscoroutinefunction(callback):
                await callback(data)
            else:
                callback(data)

    def publish_threadsafe(self, event: str, data: Any = None) -> None:
        asyncio.run_coroutine_threadsafe(self.publish(event, data), self._loop)
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd jarvis && pytest tests/test_bus.py -v
```

Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add jarvis/bus.py jarvis/tests/test_bus.py
git commit -m "feat: event bus with pub/sub and thread-safe publish"
```

---

## Task 3: ToolsRegistry

**Files:**
- Create: `jarvis/brain/tools_registry.py`
- Create: `jarvis/tests/test_tools_registry.py`

- [ ] **Step 1: Write the failing tests**

Create `jarvis/tests/test_tools_registry.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd jarvis && pytest tests/test_tools_registry.py -v
```

Expected: `ImportError: No module named 'brain.tools_registry'`

- [ ] **Step 3: Implement `jarvis/brain/tools_registry.py`**

```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd jarvis && pytest tests/test_tools_registry.py -v
```

Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add jarvis/brain/tools_registry.py jarvis/tests/test_tools_registry.py
git commit -m "feat: tools registry for Claude plugin declarations"
```

---

## Task 4: Memory

**Files:**
- Create: `jarvis/brain/memory.py`
- Create: `jarvis/tests/test_memory.py`

- [ ] **Step 1: Write the failing tests**

Create `jarvis/tests/test_memory.py`:

```python
import os
import tempfile
import pytest
from brain.memory import Memory


@pytest.fixture
def memory():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        path = f.name
    mem = Memory(path)
    yield mem
    os.unlink(path)


def test_save_and_retrieve_messages(memory):
    memory.save_message("user", "hello")
    memory.save_message("assistant", "hi there")
    summary = memory.get_context_summary()
    assert "hello" in summary
    assert "hi there" in summary


def test_save_and_retrieve_facts(memory):
    memory.save_fact("user", "name", "Elone")
    summary = memory.get_context_summary()
    assert "name" in summary
    assert "Elone" in summary


def test_fact_upsert_overwrites_old_value(memory):
    memory.save_fact("user", "city", "Paris")
    memory.save_fact("user", "city", "Lyon")
    summary = memory.get_context_summary()
    assert "Lyon" in summary
    assert "Paris" not in summary


def test_empty_memory_returns_empty_string(memory):
    assert memory.get_context_summary() == ""


def test_context_respects_n_messages_limit(memory):
    for i in range(30):
        memory.save_message("user", f"message {i}")
    summary = memory.get_context_summary(n_messages=5)
    assert "message 29" in summary
    assert "message 0" not in summary
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd jarvis && pytest tests/test_memory.py -v
```

Expected: `ImportError: No module named 'brain.memory'`

- [ ] **Step 3: Implement `jarvis/brain/memory.py`**

```python
import sqlite3
from datetime import datetime


class Memory:
    def __init__(self, db_path: str = "jarvis_memory.db"):
        self.db_path = db_path
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS facts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL,
                    key TEXT NOT NULL,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(category, key)
                )
            """)

    def save_message(self, role: str, content: str) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT INTO conversations (timestamp, role, content) VALUES (?, ?, ?)",
                (datetime.utcnow().isoformat(), role, content),
            )

    def save_fact(self, category: str, key: str, value: str) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """INSERT INTO facts (category, key, value, updated_at)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(category, key)
                   DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at""",
                (category, key, value, datetime.utcnow().isoformat()),
            )

    def get_context_summary(self, n_messages: int = 20) -> str:
        with sqlite3.connect(self.db_path) as conn:
            rows = conn.execute(
                "SELECT role, content FROM conversations ORDER BY id DESC LIMIT ?",
                (n_messages,),
            ).fetchall()
            facts = conn.execute(
                "SELECT category, key, value FROM facts ORDER BY category, key"
            ).fetchall()

        parts = []
        if facts:
            parts.append("Known facts about the user:")
            for cat, key, val in facts:
                parts.append(f"  - {cat}.{key} = {val}")
        if rows:
            parts.append(f"\nRecent conversation (last {len(rows)} messages):")
            for role, content in reversed(rows):
                parts.append(f"  {role}: {content[:200]}")

        return "\n".join(parts) if parts else ""
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd jarvis && pytest tests/test_memory.py -v
```

Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add jarvis/brain/memory.py jarvis/tests/test_memory.py
git commit -m "feat: SQLite memory for conversations and facts"
```

---

## Task 5: ClaudeClient

**Files:**
- Create: `jarvis/brain/claude_client.py`
- Create: `jarvis/tests/test_claude_client.py`

- [ ] **Step 1: Write the failing tests**

Create `jarvis/tests/test_claude_client.py`:

```python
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
    os.unlink(path)


@pytest.fixture
def registry():
    return ToolsRegistry()


@pytest.fixture
def client(memory, registry):
    return ClaudeClient(
        model="claude-sonnet-4-6",
        max_tokens=1024,
        memory=memory,
        registry=registry,
        api_key="fake-key",
    )


def _make_response(*blocks):
    resp = MagicMock()
    resp.content = list(blocks)
    return resp


def _text_block(text):
    b = MagicMock()
    b.type = "text"
    b.text = text
    return b


def _tool_block(name, input_data, tool_id):
    b = MagicMock()
    b.type = "tool_use"
    b.name = name
    b.input = input_data
    b.id = tool_id
    return b


async def test_send_returns_text(client):
    with patch.object(client.client.messages, "create",
                      return_value=_make_response(_text_block("Hello."))):
        text, tool_calls = await client.send("hi")
    assert text == "Hello."
    assert tool_calls == []


async def test_send_returns_tool_calls(client, registry):
    registry.register(
        {"name": "get_weather", "description": "weather", "input_schema": {"type": "object", "properties": {}}},
        lambda args: "sunny",
    )
    with patch.object(client.client.messages, "create",
                      return_value=_make_response(_tool_block("get_weather", {"city": "Paris"}, "tid1"))):
        text, tool_calls = await client.send("weather in Paris?")
    assert text == ""
    assert len(tool_calls) == 1
    assert tool_calls[0] == {"name": "get_weather", "input": {"city": "Paris"}, "id": "tid1"}


async def test_send_with_tool_result_returns_text(client):
    tool_calls = [{"name": "get_weather", "input": {"city": "Paris"}, "id": "tid1"}]
    tool_results = [{"tool_use_id": "tid1", "content": "sunny"}]
    with patch.object(client.client.messages, "create",
                      return_value=_make_response(_text_block("It is sunny in Paris."))):
        response = await client.send_with_tool_result("weather?", tool_calls, tool_results)
    assert response == "It is sunny in Paris."


async def test_memory_context_injected_in_system_prompt(client, memory):
    memory.save_fact("user", "name", "Elone")
    with patch.object(client.client.messages, "create",
                      return_value=_make_response(_text_block("Hi."))) as mock_create:
        await client.send("hello")
    system_text = mock_create.call_args[1]["system"][0]["text"]
    assert "Elone" in system_text


async def test_prompt_cache_control_present(client):
    with patch.object(client.client.messages, "create",
                      return_value=_make_response(_text_block("ok"))) as mock_create:
        await client.send("hello")
    system = mock_create.call_args[1]["system"]
    assert system[0].get("cache_control") == {"type": "ephemeral"}
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd jarvis && pytest tests/test_claude_client.py -v
```

Expected: `ImportError: No module named 'brain.claude_client'`

- [ ] **Step 3: Implement `jarvis/brain/claude_client.py`**

```python
import anthropic
from .memory import Memory
from .tools_registry import ToolsRegistry


class ClaudeClient:
    def __init__(self, model: str, max_tokens: int, memory: Memory,
                 registry: ToolsRegistry, api_key: str):
        self.model = model
        self.max_tokens = max_tokens
        self.memory = memory
        self.registry = registry
        self.client = anthropic.Anthropic(api_key=api_key)

    def _system_prompt(self) -> list[dict]:
        context = self.memory.get_context_summary()
        text = "You are Jarvis, a personal AI assistant. You are helpful, precise, and slightly formal."
        if context:
            text += f"\n\n{context}"
        return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]

    async def send(self, user_message: str) -> tuple[str, list[dict]]:
        tools = self.registry.get_definitions()
        kwargs = dict(
            model=self.model,
            max_tokens=self.max_tokens,
            system=self._system_prompt(),
            messages=[{"role": "user", "content": user_message}],
        )
        if tools:
            kwargs["tools"] = tools

        response = self.client.messages.create(**kwargs)

        text = ""
        tool_calls = []
        for block in response.content:
            if block.type == "tool_use":
                tool_calls.append({"name": block.name, "input": block.input, "id": block.id})
            elif block.type == "text":
                text = block.text

        return text, tool_calls

    async def send_with_tool_result(self, original_message: str,
                                    tool_calls: list[dict],
                                    tool_results: list[dict]) -> str:
        tools = self.registry.get_definitions()
        tool_use_blocks = [
            {"type": "tool_use", "id": tc["id"], "name": tc["name"], "input": tc["input"]}
            for tc in tool_calls
        ]
        tool_result_blocks = [
            {"type": "tool_result", "tool_use_id": tr["tool_use_id"], "content": tr["content"]}
            for tr in tool_results
        ]
        messages = [
            {"role": "user", "content": original_message},
            {"role": "assistant", "content": tool_use_blocks},
            {"role": "user", "content": tool_result_blocks},
        ]
        kwargs = dict(
            model=self.model,
            max_tokens=self.max_tokens,
            system=self._system_prompt(),
            messages=messages,
        )
        if tools:
            kwargs["tools"] = tools

        response = self.client.messages.create(**kwargs)
        for block in response.content:
            if block.type == "text":
                return block.text
        return ""
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd jarvis && pytest tests/test_claude_client.py -v
```

Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add jarvis/brain/claude_client.py jarvis/tests/test_claude_client.py
git commit -m "feat: Claude client with tool use loop and prompt caching"
```

---

## Task 6: BasePlugin

**Files:**
- Create: `jarvis/plugins/base.py`
- Create: `jarvis/tests/test_base_plugin.py`

- [ ] **Step 1: Write the failing tests**

Create `jarvis/tests/test_base_plugin.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd jarvis && pytest tests/test_base_plugin.py -v
```

Expected: `ImportError: No module named 'plugins.base'`

- [ ] **Step 3: Implement `jarvis/plugins/base.py`**

```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd jarvis && pytest tests/test_base_plugin.py -v
```

Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add jarvis/plugins/base.py jarvis/tests/test_base_plugin.py
git commit -m "feat: BasePlugin abstract class with auto tool registration"
```

---

## Task 7: Engine

**Files:**
- Create: `jarvis/engine.py`
- Create: `jarvis/tests/test_engine.py`

- [ ] **Step 1: Write the failing tests**

Create `jarvis/tests/test_engine.py`:

```python
import asyncio
import os
import tempfile
import pytest
from unittest.mock import AsyncMock, MagicMock
from engine import Engine
from bus import EventBus
from brain.memory import Memory
from brain.tools_registry import ToolsRegistry


@pytest.fixture
def memory():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        path = f.name
    mem = Memory(path)
    yield mem
    os.unlink(path)


@pytest.fixture
def registry():
    return ToolsRegistry()


@pytest.fixture
def claude(registry):
    c = MagicMock()
    c.registry = registry
    c.send = AsyncMock(return_value=("Hello, I am Jarvis.", []))
    c.send_with_tool_result = AsyncMock(return_value="After tool.")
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
    engine.claude.send = AsyncMock(return_value=(
        "",
        [{"name": "test_tool", "input": {"x": 1}, "id": "id1"}],
    ))
    engine.claude.send_with_tool_result = AsyncMock(return_value="After tool.")

    await engine.start()
    responses = []
    bus.subscribe("jarvis_response", lambda d: responses.append(d))
    await bus.publish("user_input", "use the tool")

    handler.assert_called_once_with({"x": 1})
    assert responses == ["After tool."]


async def test_engine_handles_claude_error(bus, engine):
    engine.claude.send = AsyncMock(side_effect=Exception("API down"))
    await engine.start()
    responses = []
    bus.subscribe("jarvis_response", lambda d: responses.append(d))
    await bus.publish("user_input", "hello")
    assert responses == ["Je n'ai pas pu traiter ta demande."]


async def test_engine_ignores_empty_input(bus, engine):
    await engine.start()
    await bus.publish("user_input", "")
    await bus.publish("user_input", "   ")
    engine.claude.send.assert_not_called()
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd jarvis && pytest tests/test_engine.py -v
```

Expected: `ImportError: No module named 'engine'`

- [ ] **Step 3: Implement `jarvis/engine.py`**

```python
import asyncio
import logging
from bus import EventBus
from brain.claude_client import ClaudeClient
from brain.memory import Memory

logger = logging.getLogger(__name__)


class Engine:
    def __init__(self, bus: EventBus, claude: ClaudeClient, memory: Memory):
        self.bus = bus
        self.claude = claude
        self.memory = memory

    async def start(self) -> None:
        self.bus.subscribe("user_input", self._handle_input)
        await self.bus.publish("state_change", "idle")

    async def _handle_input(self, text: str) -> None:
        if not text or not text.strip():
            return

        self.memory.save_message("user", text)
        await self.bus.publish("state_change", "thinking")

        try:
            response_text, tool_calls = await self.claude.send(text)

            if tool_calls:
                tool_results = []
                for tc in tool_calls:
                    try:
                        handler = self.claude.registry.get_handler(tc["name"])
                        result = await handler(tc["input"])
                    except Exception as exc:
                        result = f"Erreur: {exc}"
                    tool_results.append({"tool_use_id": tc["id"], "content": result})

                response_text = await self.claude.send_with_tool_result(
                    text, tool_calls, tool_results
                )

            if not response_text:
                response_text = "Je n'ai pas pu traiter ta demande."

        except Exception:
            logger.exception("Engine error during Claude call")
            response_text = "Je n'ai pas pu traiter ta demande."

        self.memory.save_message("assistant", response_text)
        await self.bus.publish("jarvis_response", response_text)
        await self.bus.publish("state_change", "idle")
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd jarvis && pytest tests/test_engine.py -v
```

Expected: 6 passed

- [ ] **Step 5: Run all tests so far**

```bash
cd jarvis && pytest -v
```

Expected: all 25 tests pass

- [ ] **Step 6: Commit**

```bash
git add jarvis/engine.py jarvis/tests/test_engine.py
git commit -m "feat: engine — asyncio orchestrator with tool use dispatch"
```

---

## Task 8: Voice Listener

**Files:**
- Create: `jarvis/voice/listener.py`

No unit tests — hardware dependent. Manual test in Task 12.

- [ ] **Step 1: Implement `jarvis/voice/listener.py`**

```python
import logging
import struct
import threading

import numpy as np
import pyaudio
import pvporcupine
import whisper

logger = logging.getLogger(__name__)

WHISPER_SAMPLE_RATE = 16000
RECORD_SECONDS = 5
CHUNK = 1024


class Listener:
    def __init__(self, bus, picovoice_key: str,
                 whisper_model: str = "base", language: str = "fr"):
        self.bus = bus
        self.picovoice_key = picovoice_key
        self.whisper_model = whisper_model
        self.language = language
        self._running = False
        self._model = None

    def start(self) -> None:
        self._model = whisper.load_model(self.whisper_model)
        self._running = True
        threading.Thread(target=self._run, daemon=True, name="jarvis-listener").start()

    def stop(self) -> None:
        self._running = False

    def _run(self) -> None:
        porcupine = pvporcupine.create(
            access_key=self.picovoice_key, keywords=["jarvis"]
        )
        pa = pyaudio.PyAudio()
        stream = pa.open(
            rate=porcupine.sample_rate,
            channels=1,
            format=pyaudio.paInt16,
            input=True,
            frames_per_buffer=porcupine.frame_length,
        )
        logger.info("Listener started — waiting for wake word")
        try:
            while self._running:
                pcm = stream.read(porcupine.frame_length, exception_on_overflow=False)
                pcm = struct.unpack_from("h" * porcupine.frame_length, pcm)
                if porcupine.process(pcm) >= 0:
                    logger.info("Wake word detected")
                    self.bus.publish_threadsafe("state_change", "listening")
                    text = self._record_and_transcribe(pa)
                    if text:
                        logger.info(f"Transcribed: {text!r}")
                        self.bus.publish_threadsafe("user_input", text)
        finally:
            stream.stop_stream()
            stream.close()
            pa.terminate()
            porcupine.delete()

    def _record_and_transcribe(self, pa: pyaudio.PyAudio) -> str:
        rec = pa.open(
            rate=WHISPER_SAMPLE_RATE,
            channels=1,
            format=pyaudio.paFloat32,
            input=True,
            frames_per_buffer=CHUNK,
        )
        frames = []
        try:
            for _ in range(int(WHISPER_SAMPLE_RATE / CHUNK * RECORD_SECONDS)):
                data = rec.read(CHUNK, exception_on_overflow=False)
                frames.append(np.frombuffer(data, dtype=np.float32))
        finally:
            rec.stop_stream()
            rec.close()

        audio = np.concatenate(frames)
        result = self._model.transcribe(audio, language=self.language, fp16=False)
        return result["text"].strip()
```

- [ ] **Step 2: Commit**

```bash
git add jarvis/voice/listener.py
git commit -m "feat: voice listener — wake word + Whisper transcription"
```

---

## Task 9: Voice Speaker

**Files:**
- Create: `jarvis/voice/speaker.py`

No unit tests — hardware dependent. Manual test in Task 12.

- [ ] **Step 1: Implement `jarvis/voice/speaker.py`**

```python
import asyncio
import logging
import os
import tempfile

import edge_tts
import pygame

logger = logging.getLogger(__name__)


class Speaker:
    def __init__(self, bus, voice: str = "en-US-GuyNeural"):
        self.bus = bus
        self.voice = voice
        pygame.mixer.init()

    def start(self) -> None:
        self.bus.subscribe("jarvis_response", self._speak)

    async def _speak(self, text: str) -> None:
        await self.bus.publish("state_change", "speaking")
        tmp_path = None
        try:
            communicate = edge_tts.Communicate(text, self.voice)
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
                tmp_path = f.name
            await communicate.save(tmp_path)
            pygame.mixer.music.load(tmp_path)
            pygame.mixer.music.play()
            while pygame.mixer.music.get_busy():
                await asyncio.sleep(0.05)
        except Exception:
            logger.exception("TTS error")
        finally:
            await self.bus.publish("state_change", "idle")
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
```

- [ ] **Step 2: Commit**

```bash
git add jarvis/voice/speaker.py
git commit -m "feat: voice speaker — edge-tts synthesis + pygame playback"
```

---

## Task 10: System Tray

**Files:**
- Create: `jarvis/ui/tray.py`

- [ ] **Step 1: Implement `jarvis/ui/tray.py`**

```python
import threading
from typing import Callable

import pystray
from PIL import Image, ImageDraw

_STATE_COLORS = {
    "idle": (128, 128, 128),
    "listening": (0, 200, 0),
    "thinking": (255, 165, 0),
    "speaking": (30, 120, 255),
}


def _make_icon_image(state: str) -> Image.Image:
    color = _STATE_COLORS.get(state, (128, 128, 128))
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse([4, 4, 60, 60], fill=color)
    return img


class Tray:
    def __init__(self, bus, on_open: Callable, on_quit: Callable):
        self.bus = bus
        self.on_open = on_open
        self.on_quit = on_quit
        self._icon: pystray.Icon | None = None
        self._muted = False

    def start(self) -> None:
        self.bus.subscribe("state_change", self._on_state_change)
        menu = pystray.Menu(
            pystray.MenuItem("Ouvrir Jarvis", lambda icon, item: self.on_open()),
            pystray.MenuItem("Muet / Activer", lambda icon, item: self._toggle_mute()),
            pystray.MenuItem("Quitter", lambda icon, item: self.on_quit()),
        )
        self._icon = pystray.Icon("jarvis", _make_icon_image("idle"), "Jarvis", menu)
        threading.Thread(target=self._icon.run, daemon=True, name="jarvis-tray").start()

    def _toggle_mute(self) -> None:
        self._muted = not self._muted

    def _on_state_change(self, state: str) -> None:
        if self._icon:
            self._icon.icon = _make_icon_image(state)
```

- [ ] **Step 2: Commit**

```bash
git add jarvis/ui/tray.py
git commit -m "feat: system tray with state-colored icon"
```

---

## Task 11: Main Window

**Files:**
- Create: `jarvis/ui/main_window.py`

- [ ] **Step 1: Implement `jarvis/ui/main_window.py`**

```python
import asyncio
import tkinter as tk

import customtkinter as ctk

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

_STATE_DISPLAY = {
    "idle": ("● idle", "gray"),
    "listening": ("● listening", "#00c800"),
    "thinking": ("● thinking", "orange"),
    "speaking": ("● speaking", "#1e78ff"),
}


class MainWindow:
    def __init__(self, bus, loop: asyncio.AbstractEventLoop):
        self.bus = bus
        self.loop = loop
        self.root = ctk.CTk()
        self.root.title("Jarvis")
        self.root.geometry("620x720")
        self.root.protocol("WM_DELETE_WINDOW", self._hide)
        self._build_ui()
        bus.subscribe("state_change", self._on_state_change)
        bus.subscribe("jarvis_response", self._on_response)
        bus.subscribe("user_input", self._on_user_input)

    def _build_ui(self) -> None:
        self._state_label = ctk.CTkLabel(
            self.root, text="● idle", text_color="gray", font=("Helvetica", 13)
        )
        self._state_label.pack(pady=(12, 0))

        self._chat = ctk.CTkScrollableFrame(self.root, fg_color="transparent")
        self._chat.pack(fill="both", expand=True, padx=12, pady=10)

        input_row = ctk.CTkFrame(self.root, fg_color="transparent")
        input_row.pack(fill="x", padx=12, pady=(0, 12))

        self._entry = ctk.CTkEntry(input_row, placeholder_text="Écris ta commande…")
        self._entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self._entry.bind("<Return>", self._send_text)

        ctk.CTkButton(input_row, text="Envoyer", width=90, command=self._send_text).pack(
            side="right"
        )

    def _add_bubble(self, role: str, text: str) -> None:
        is_user = role == "user"
        fg = "#1f538d" if is_user else "#2b2b2b"
        anchor = "e" if is_user else "w"
        lbl = ctk.CTkLabel(
            self._chat,
            text=text,
            wraplength=480,
            justify="left",
            fg_color=fg,
            corner_radius=10,
            padx=12,
            pady=8,
        )
        lbl.pack(anchor=anchor, pady=3, padx=6)
        self._chat._parent_canvas.yview_moveto(1.0)

    def _send_text(self, _event=None) -> None:
        text = self._entry.get().strip()
        if not text:
            return
        self._entry.delete(0, tk.END)
        asyncio.run_coroutine_threadsafe(
            self.bus.publish("user_input", text), self.loop
        )

    def _on_user_input(self, text: str) -> None:
        self.root.after(0, lambda: self._add_bubble("user", text))

    def _on_response(self, text: str) -> None:
        self.root.after(0, lambda: self._add_bubble("assistant", text))

    def _on_state_change(self, state: str) -> None:
        label, color = _STATE_DISPLAY.get(state, ("● " + state, "gray"))
        self.root.after(
            0, lambda: self._state_label.configure(text=label, text_color=color)
        )

    def show(self) -> None:
        self.root.after(0, lambda: (self.root.deiconify(), self.root.lift()))

    def _hide(self) -> None:
        self.root.withdraw()

    def run(self) -> None:
        self.root.mainloop()
```

- [ ] **Step 2: Commit**

```bash
git add jarvis/ui/main_window.py
git commit -m "feat: main window — dark chat UI with CustomTkinter"
```

---

## Task 12: Entry Point + Manual Test

**Files:**
- Create: `jarvis/main.py`

- [ ] **Step 1: Create `jarvis/.env` from example**

```bash
cp jarvis/.env.example jarvis/.env
# Edit .env and fill in ANTHROPIC_API_KEY and PICOVOICE_ACCESS_KEY
```

- [ ] **Step 2: Implement `jarvis/main.py`**

```python
import asyncio
import logging
import os
import threading

import yaml
from dotenv import load_dotenv

from brain.claude_client import ClaudeClient
from brain.memory import Memory
from brain.tools_registry import ToolsRegistry
from bus import EventBus
from engine import Engine
from ui.main_window import MainWindow
from ui.tray import Tray
from voice.listener import Listener
from voice.speaker import Speaker

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


def load_config(path: str = "config.yaml") -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def main() -> None:
    load_dotenv()
    config = load_config()

    bus = EventBus()
    registry = ToolsRegistry()
    memory = Memory(config["memory"]["db_path"])

    claude = ClaudeClient(
        model=config["claude"]["model"],
        max_tokens=config["claude"]["max_tokens"],
        memory=memory,
        registry=registry,
        api_key=os.environ["ANTHROPIC_API_KEY"],
    )

    loop = asyncio.new_event_loop()
    bus.set_loop(loop)

    engine = Engine(bus, claude, memory)
    speaker = Speaker(bus, voice=config["voice"]["tts_voice"])
    listener = Listener(
        bus=bus,
        picovoice_key=os.environ["PICOVOICE_ACCESS_KEY"],
        whisper_model=config["voice"]["whisper_model"],
        language=config["voice"]["language"],
    )
    window = MainWindow(bus, loop)
    tray = Tray(bus=bus, on_open=window.show, on_quit=lambda: os._exit(0))

    async def start_components() -> None:
        await engine.start()
        speaker.start()

    def run_loop() -> None:
        loop.run_until_complete(start_components())
        loop.run_forever()

    listener.start()
    tray.start()
    threading.Thread(target=run_loop, daemon=True, name="jarvis-asyncio").start()
    window.run()  # blocks — tkinter mainloop must run on main thread


if __name__ == "__main__":
    main()
```

- [ ] **Step 3: Run all unit tests**

```bash
cd jarvis && pytest -v
```

Expected: 25 tests, all pass.

- [ ] **Step 4: Manual test — text input**

```bash
cd jarvis && python main.py
```

1. The system tray icon should appear (gray circle).
2. A window should appear (or open from tray).
3. Type "Bonjour Jarvis" in the text field and press Enter.
4. Expected: Jarvis responds in the chat and speaks the response.
5. Tray icon should cycle: gray → orange (thinking) → blue (speaking) → gray.

- [ ] **Step 5: Manual test — voice input**

1. With Jarvis running, say "Hey Jarvis" clearly.
2. Expected: tray turns green (listening), then orange (thinking) after ~1s.
3. Say "Quel temps fait-il aujourd'hui ?"
4. Expected: Jarvis responds that it doesn't have weather tools yet (Phase 3).

- [ ] **Step 6: Commit**

```bash
git add jarvis/main.py jarvis/.env.example
git commit -m "feat: jarvis phase 1 complete — core engine + voice + UI"
```

---

## Post-Phase Checklist

- [ ] All 25 unit tests pass
- [ ] Text input → Claude response → TTS works end-to-end
- [ ] Wake word triggers listening state
- [ ] System tray reflects state changes
- [ ] Window hides to tray on close, process stays alive
- [ ] Memory persists across restarts (`jarvis_memory.db` exists)
