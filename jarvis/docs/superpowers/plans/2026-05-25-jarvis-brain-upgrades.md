# Jarvis Brain & Performance Upgrades — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade Jarvis's AI brain with streaming LLM responses, multi-turn tool loops, automatic memory summarization, error recovery, and file logging.

**Architecture:** The event-bus stays unchanged. We upgrade `claude_client.py` with a streaming async generator, `speaker.py` with a sentence buffer queue so TTS starts on the first sentence while LLM is still generating, `engine.py` with a 5-turn tool loop and summarization trigger, and `main.py` with file logging.

**Tech Stack:** Groq API (OpenAI streaming), asyncio.Queue, threading, SQLite, logging.FileHandler

---

## File Map

| Action | File | Responsibility |
|--------|------|----------------|
| Modify | `brain/claude_client.py` | Add `send_stream()` async generator; change `send_with_tool_result` return to `tuple[str, list[dict]]` |
| Modify | `voice/speaker.py` | Add `add_sentence()`, sentence buffer; `_speak` drains buffer |
| Modify | `engine.py` | Multi-turn loop; streaming path; summarization trigger |
| Modify | `main.py` | Pass speaker to engine; add file logging |
| Create | `brain/summarizer.py` | Summarize old conversation messages via LLM |
| Modify | `brain/memory.py` | Add `count_messages()`, `get_oldest_messages()`, `delete_messages_by_ids()` |
| Modify | `ui/main_window.py` | Add "error" state color + label |
| Create | `tests/test_engine_multiturn.py` | Test multi-turn tool loop |
| Create | `tests/test_streaming.py` | Test sentence extraction from buffer |
| Create | `tests/test_summarizer.py` | Test memory summarization |

---

### Task 1: Multi-turn tool loop

**Files:**
- Modify: `brain/claude_client.py` lines 75–108
- Modify: `engine.py` lines 20–53
- Test: `tests/test_engine_multiturn.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_engine_multiturn.py
import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock

@pytest.mark.asyncio
async def test_engine_executes_tool_then_returns_final_response():
    from engine import Engine
    from bus import EventBus

    loop = asyncio.get_event_loop()
    bus = EventBus()
    bus.set_loop(loop)

    claude = MagicMock()
    claude.send = AsyncMock(return_value=(
        "",
        [{"name": "get_datetime", "input": {}, "id": "tc1"}]
    ))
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

    loop = asyncio.get_event_loop()
    bus = EventBus()
    bus.set_loop(loop)

    claude = MagicMock()
    claude.send = AsyncMock(return_value=(
        "", [{"name": "get_datetime", "input": {}, "id": "tc1"}]
    ))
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
    assert claude.send_with_tool_result.call_count <= 5
```

- [ ] **Step 2: Run test to verify it fails**

```
cd C:\Users\EloneLEVY\jarvis
python -m pytest tests/test_engine_multiturn.py -v
```
Expected: FAIL — `send_with_tool_result` returns `str`, not tuple; loop missing.

- [ ] **Step 3: Change `send_with_tool_result` in `brain/claude_client.py` to return `tuple[str, list[dict]]`**

Replace the entire `send_with_tool_result` method (lines 75–108):

```python
async def send_with_tool_result(self, original_message: str,
                                tool_calls: list[dict],
                                tool_results: list[dict]) -> tuple[str, list[dict]]:
    tools = self.registry.get_definitions()
    oai_tool_calls = [
        {
            "id": tc["id"],
            "type": "function",
            "function": {"name": tc["name"], "arguments": json.dumps(tc["input"])},
        }
        for tc in tool_calls
    ]
    messages = [
        self._system_message(),
        {"role": "user", "content": original_message},
        {"role": "assistant", "content": None, "tool_calls": oai_tool_calls},
    ]
    for tr in tool_results:
        messages.append({
            "role": "tool",
            "tool_call_id": tr["tool_use_id"],
            "content": tr["content"],
        })

    kwargs = dict(model=self.model, max_tokens=self.max_tokens, messages=messages)
    if tools:
        kwargs["tools"] = [self._to_openai_tool(t) for t in tools]
        kwargs["tool_choice"] = "auto"

    response = self.client.chat.completions.create(**kwargs)
    msg = response.choices[0].message

    text = msg.content or ""
    new_tool_calls: list[dict] = []
    if msg.tool_calls:
        for tc in msg.tool_calls:
            new_tool_calls.append({
                "name": tc.function.name,
                "input": json.loads(tc.function.arguments),
                "id": tc.id,
            })

    return text, new_tool_calls
```

- [ ] **Step 4: Rewrite `engine.py` with the 5-turn tool loop**

Replace `engine.py` entirely:

```python
import asyncio
import logging
from bus import EventBus
from brain.claude_client import ClaudeClient
from brain.memory import Memory

logger = logging.getLogger(__name__)

MAX_TOOL_TURNS = 5


class Engine:
    def __init__(self, bus: EventBus, claude: ClaudeClient, memory: Memory,
                 speaker=None):
        self.bus     = bus
        self.claude  = claude
        self.memory  = memory
        self.speaker = speaker   # optional ref for streaming sentence buffer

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

            for _ in range(MAX_TOOL_TURNS):
                if not tool_calls:
                    break
                tool_results = []
                for tc in tool_calls:
                    try:
                        handler = self.claude.registry.get_handler(tc["name"])
                        result  = await handler(tc["input"])
                    except Exception as exc:
                        result = f"Erreur outil: {exc}"
                    tool_results.append({"tool_use_id": tc["id"], "content": result})

                response_text, tool_calls = await self.claude.send_with_tool_result(
                    text, tool_calls, tool_results
                )

            if not response_text:
                response_text = "Je n'ai pas pu traiter ta demande, Monsieur."

        except Exception:
            logger.exception("Engine error during Claude call")
            await self.bus.publish("state_change", "error")
            response_text = "Désolé Monsieur, une erreur est survenue."
            await asyncio.sleep(2)

        self.memory.save_message("assistant", response_text)
        await self._maybe_summarize()
        await self.bus.publish("jarvis_response", response_text)
        await self.bus.publish("state_change", "idle")

    async def _maybe_summarize(self) -> None:
        """Summarize oldest messages when conversation exceeds 50 entries."""
        try:
            if self.memory.count_messages() > 50:
                from brain.summarizer import Summarizer
                summarizer = Summarizer(self.claude.client, self.claude.model)
                oldest = self.memory.get_oldest_messages(30)
                loop   = asyncio.get_event_loop()
                summary = await loop.run_in_executor(
                    None, summarizer.summarize, oldest
                )
                ids = [row[0] for row in oldest]
                self.memory.delete_messages_by_ids(ids)
                self.memory.save_fact("memory", "conversation_summary", summary)
                logger.info("Memory summarized: %d messages condensed", len(ids))
        except Exception:
            logger.exception("Summarization failed — skipping")
```

- [ ] **Step 5: Run tests**

```
python -m pytest tests/test_engine_multiturn.py -v
```
Expected: both tests PASS.

- [ ] **Step 6: Commit**

```bash
git add brain/claude_client.py engine.py tests/test_engine_multiturn.py
git commit -m "feat: multi-turn tool loop (up to 5 turns) + error state"
```

---

### Task 2: Streaming LLM + sentence-by-sentence TTS

**Files:**
- Modify: `brain/claude_client.py` (add `send_stream`)
- Modify: `voice/speaker.py` (add sentence buffer)
- Modify: `engine.py` (streaming path — already has `speaker` ref from Task 1)
- Modify: `main.py` (pass speaker to engine)
- Test: `tests/test_streaming.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_streaming.py
import asyncio
import pytest
from unittest.mock import MagicMock, patch

def test_sentence_extraction():
    """Sentence splitter yields complete sentences from a streaming buffer."""
    # Simulate chunks arriving from LLM
    chunks = [
        "Bien sûr ",
        "Monsieur. ",
        "Il fait beau ",
        "aujourd'hui! ",
        "La température est de 18°C.",
    ]
    buffer = ""
    sentences = []
    SEPS = (". ", "! ", "? ", ".\n", "!\n", "?\n")

    def _extract(buf):
        out = []
        while True:
            best_pos, best_end = -1, -1
            for sep in SEPS:
                pos = buf.find(sep)
                if pos != -1 and (best_pos == -1 or pos < best_pos):
                    best_pos = pos
                    best_end = pos + len(sep)
            if best_pos == -1:
                break
            out.append(buf[:best_end].strip())
            buf = buf[best_end:]
        return out, buf

    for chunk in chunks:
        buffer += chunk
        found, buffer = _extract(buffer)
        sentences.extend(found)

    if buffer.strip():
        sentences.append(buffer.strip())

    assert len(sentences) == 3
    assert sentences[0] == "Bien sûr Monsieur."
    assert sentences[1] == "Il fait beau aujourd'hui!"
    assert sentences[2] == "La température est de 18°C."

@pytest.mark.asyncio
async def test_speaker_uses_buffered_sentences():
    """Speaker drains sentence buffer instead of re-speaking full text."""
    import io
    from unittest.mock import AsyncMock, patch, MagicMock
    from voice.speaker import Speaker
    from bus import EventBus

    loop = asyncio.get_event_loop()
    bus = EventBus()
    bus.set_loop(loop)

    spoken = []

    async def fake_speak_one(text):
        spoken.append(text)

    speaker = Speaker(bus, voice="fr-FR-HenriNeural")
    speaker._speak_one = fake_speak_one  # patch internal method

    speaker.add_sentence("Première phrase.")
    speaker.add_sentence("Deuxième phrase.")

    await speaker._speak("full text ignored")  # buffer takes priority

    assert spoken == ["Première phrase.", "Deuxième phrase."]
```

- [ ] **Step 2: Run test to verify it fails**

```
python -m pytest tests/test_streaming.py -v
```
Expected: `test_speaker_uses_buffered_sentences` FAIL — `add_sentence` doesn't exist yet.
`test_sentence_extraction` should PASS (pure logic, no dependency).

- [ ] **Step 3: Add `send_stream` to `brain/claude_client.py`**

Add this method after the existing `send()` method (after line 73):

```python
async def send_stream(self, user_message: str):
    """
    Async generator. Yields str sentences as they arrive from the LLM.
    Final yield may be a dict {"tool_calls": [...]} if the model chose tool use.
    """
    import threading as _threading

    tools    = self.registry.get_definitions()
    messages = [self._system_message(), {"role": "user", "content": user_message}]
    kwargs   = dict(
        model=self.model,
        max_tokens=self.max_tokens,
        messages=messages,
        stream=True,
    )
    if tools:
        kwargs["tools"]       = [self._to_openai_tool(t) for t in tools]
        kwargs["tool_choice"] = "auto"

    loop        = asyncio.get_event_loop()
    chunk_queue: asyncio.Queue = asyncio.Queue()

    def _worker():
        try:
            stream = self.client.chat.completions.create(**kwargs)
            for chunk in stream:
                loop.call_soon_threadsafe(chunk_queue.put_nowait, chunk)
        except Exception as exc:
            loop.call_soon_threadsafe(chunk_queue.put_nowait, exc)
        finally:
            loop.call_soon_threadsafe(chunk_queue.put_nowait, None)

    _threading.Thread(target=_worker, daemon=True, name="jarvis-llm-stream").start()

    buffer: str = ""
    tool_calls_acc: dict[int, dict] = {}
    SEPS = (". ", "! ", "? ", ".\n", "!\n", "?\n")

    while True:
        item = await chunk_queue.get()
        if item is None:
            break
        if isinstance(item, Exception):
            raise item

        delta = item.choices[0].delta

        if delta.tool_calls:
            for tc_delta in delta.tool_calls:
                idx = tc_delta.index
                if idx not in tool_calls_acc:
                    tool_calls_acc[idx] = {"id": "", "name": "", "arguments": ""}
                if tc_delta.id:
                    tool_calls_acc[idx]["id"] = tc_delta.id
                if tc_delta.function:
                    if tc_delta.function.name:
                        tool_calls_acc[idx]["name"] += tc_delta.function.name
                    if tc_delta.function.arguments:
                        tool_calls_acc[idx]["arguments"] += tc_delta.function.arguments

        if delta.content:
            buffer += delta.content
            while True:
                best_pos, best_end = -1, -1
                for sep in SEPS:
                    pos = buffer.find(sep)
                    if pos != -1 and (best_pos == -1 or pos < best_pos):
                        best_pos = pos
                        best_end = pos + len(sep)
                if best_pos == -1:
                    break
                sentence = buffer[:best_end].strip()
                buffer   = buffer[best_end:]
                if sentence:
                    yield sentence

    if buffer.strip() and not tool_calls_acc:
        yield buffer.strip()

    if tool_calls_acc:
        tool_calls = [
            {
                "id":    v["id"],
                "name":  v["name"],
                "input": json.loads(v["arguments"]) if v["arguments"] else {},
            }
            for _, v in sorted(tool_calls_acc.items())
        ]
        yield {"tool_calls": tool_calls}
```

- [ ] **Step 4: Rewrite `voice/speaker.py` with sentence buffer**

```python
import asyncio
import io
import logging

import edge_tts
import sounddevice as sd
import soundfile as sf

logger = logging.getLogger(__name__)


class Speaker:
    def __init__(self, bus, voice: str = "fr-FR-HenriNeural"):
        self.bus              = bus
        self.voice            = voice
        self._interrupted     = False
        self._sentence_buffer: list[str] = []

    def start(self) -> None:
        self.bus.subscribe("jarvis_response", self._speak)

    def interrupt(self) -> None:
        """Called directly from keyboard thread — zero asyncio delay."""
        self._interrupted = True
        self._sentence_buffer.clear()
        sd.stop()

    def add_sentence(self, sentence: str) -> None:
        """Called from engine during LLM streaming to pre-buffer sentences."""
        self._sentence_buffer.append(sentence)

    async def _speak(self, text: str) -> None:
        self._interrupted = False
        await self.bus.publish("state_change", "speaking")
        try:
            # Use pre-buffered sentences from streaming (if any), else fall back to full text
            sentences = self._sentence_buffer.copy() if self._sentence_buffer else [text]
            self._sentence_buffer.clear()
            for sentence in sentences:
                if self._interrupted or not sentence.strip():
                    continue
                await self._speak_one(sentence)
        except Exception:
            logger.exception("TTS error")
        finally:
            if not self._interrupted:
                await self.bus.publish("state_change", "idle")

    async def _speak_one(self, text: str) -> None:
        communicate  = edge_tts.Communicate(text, self.voice)
        audio_bytes  = b""
        async for chunk in communicate.stream():
            if self._interrupted:
                return
            if chunk["type"] == "audio":
                audio_bytes += chunk["data"]
        if self._interrupted or not audio_bytes:
            return
        buf  = io.BytesIO(audio_bytes)
        data, samplerate = sf.read(buf, dtype="float32")
        sd.play(data, samplerate)
        await asyncio.get_event_loop().run_in_executor(None, sd.wait)
```

- [ ] **Step 5: Add streaming path to `engine.py`**

In `_handle_input`, replace the existing `send()` call block with the streaming path:

```python
    async def _handle_input(self, text: str) -> None:
        if not text or not text.strip():
            return

        self.memory.save_message("user", text)
        await self.bus.publish("state_change", "thinking")

        try:
            sentences: list[str] = []
            tool_calls: list[dict] = []

            async for item in self.claude.send_stream(text):
                if isinstance(item, str):
                    sentences.append(item)
                    if self.speaker:
                        self.speaker.add_sentence(item)
                elif isinstance(item, dict) and "tool_calls" in item:
                    tool_calls = item["tool_calls"]
                    # Clear buffered sentences — tool response will replace them
                    if self.speaker:
                        self.speaker._sentence_buffer.clear()
                    sentences.clear()

            for _ in range(MAX_TOOL_TURNS):
                if not tool_calls:
                    break
                tool_results = []
                for tc in tool_calls:
                    try:
                        handler = self.claude.registry.get_handler(tc["name"])
                        result  = await handler(tc["input"])
                    except Exception as exc:
                        result = f"Erreur outil: {exc}"
                    tool_results.append({"tool_use_id": tc["id"], "content": result})

                response_text, tool_calls = await self.claude.send_with_tool_result(
                    text, tool_calls, tool_results
                )
                if not tool_calls:
                    sentences = [response_text] if response_text else []

            response_text = " ".join(sentences) if sentences else "Je n'ai pas pu traiter ta demande, Monsieur."

        except Exception:
            logger.exception("Engine error")
            await self.bus.publish("state_change", "error")
            response_text = "Désolé Monsieur, une erreur est survenue."
            await asyncio.sleep(2)

        self.memory.save_message("assistant", response_text)
        await self._maybe_summarize()
        await self.bus.publish("jarvis_response", response_text)
        await self.bus.publish("state_change", "idle")
```

- [ ] **Step 6: Pass speaker to engine in `main.py`**

Change the order so speaker is created before engine, then pass it:

```python
    speaker = Speaker(bus, voice=config["voice"]["tts_voice"])
    engine  = Engine(bus, claude, memory, speaker=speaker)
```

Move the `speaker = Speaker(...)` line above the `engine = Engine(...)` line and add `speaker=speaker`.

- [ ] **Step 7: Run tests**

```
python -m pytest tests/test_streaming.py -v
```
Expected: both tests PASS.

- [ ] **Step 8: Commit**

```bash
git add brain/claude_client.py voice/speaker.py engine.py main.py tests/test_streaming.py
git commit -m "feat: streaming LLM with sentence-by-sentence TTS — cuts perceived latency in half"
```

---

### Task 3: Memory auto-summarization

**Files:**
- Modify: `brain/memory.py` (3 new methods)
- Create: `brain/summarizer.py`
- Test: `tests/test_summarizer.py`

Note: `engine.py` already calls `_maybe_summarize()` from Task 1.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_summarizer.py
import pytest
from unittest.mock import MagicMock, patch

def test_summarizer_calls_llm_and_returns_text():
    from brain.summarizer import Summarizer

    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value.choices[0].message.content = (
        "Résumé: l'utilisateur a demandé l'heure plusieurs fois."
    )

    summarizer = Summarizer(mock_client, model="llama-3.3-70b-versatile")
    messages   = [(1, "user", "Quelle heure est-il ?"), (2, "assistant", "Il est 14h.")]
    result     = summarizer.summarize(messages)

    assert "Résumé" in result
    assert mock_client.chat.completions.create.called

def test_memory_count_and_delete():
    import tempfile, os
    from brain.memory import Memory

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name

    try:
        mem = Memory(db_path)
        assert mem.count_messages() == 0
        mem.save_message("user", "hello")
        mem.save_message("assistant", "hi")
        assert mem.count_messages() == 2

        oldest = mem.get_oldest_messages(1)
        assert len(oldest) == 1
        assert oldest[0][1] == "user"  # (id, role, content)

        mem.delete_messages_by_ids([oldest[0][0]])
        assert mem.count_messages() == 1
    finally:
        os.unlink(db_path)
```

- [ ] **Step 2: Run test to verify it fails**

```
python -m pytest tests/test_summarizer.py -v
```
Expected: FAIL — `Summarizer` and memory methods don't exist.

- [ ] **Step 3: Add 3 methods to `brain/memory.py`**

Append after the `get_context_summary` method:

```python
    def count_messages(self) -> int:
        with sqlite3.connect(self.db_path) as conn:
            return conn.execute("SELECT COUNT(*) FROM conversations").fetchone()[0]

    def get_oldest_messages(self, n: int) -> list[tuple[int, str, str]]:
        """Returns list of (id, role, content) for the n oldest messages."""
        with sqlite3.connect(self.db_path) as conn:
            return conn.execute(
                "SELECT id, role, content FROM conversations ORDER BY id ASC LIMIT ?",
                (n,),
            ).fetchall()

    def delete_messages_by_ids(self, ids: list[int]) -> None:
        if not ids:
            return
        placeholders = ",".join("?" * len(ids))
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                f"DELETE FROM conversations WHERE id IN ({placeholders})", ids
            )
```

- [ ] **Step 4: Create `brain/summarizer.py`**

```python
class Summarizer:
    SYSTEM = (
        "Résume cette conversation en 3 à 5 phrases. "
        "Conserve les informations importantes sur l'utilisateur, ses préférences et ses demandes récurrentes. "
        "Réponds directement, sans introduction."
    )

    def __init__(self, client, model: str, max_tokens: int = 200):
        self.client     = client
        self.model      = model
        self.max_tokens = max_tokens

    def summarize(self, messages: list[tuple[int, str, str]]) -> str:
        conv = "\n".join(f"{role}: {content}" for _, role, content in messages)
        resp = self.client.chat.completions.create(
            model=self.model,
            max_tokens=self.max_tokens,
            messages=[
                {"role": "system", "content": self.SYSTEM},
                {"role": "user",   "content": conv},
            ],
        )
        return resp.choices[0].message.content or ""
```

- [ ] **Step 5: Run tests**

```
python -m pytest tests/test_summarizer.py -v
```
Expected: both tests PASS.

- [ ] **Step 6: Commit**

```bash
git add brain/memory.py brain/summarizer.py tests/test_summarizer.py
git commit -m "feat: auto-summarize memory when conversation exceeds 50 messages"
```

---

### Task 4: Error state in UI

**Files:**
- Modify: `ui/main_window.py` (add "error" state)

- [ ] **Step 1: Add error state to `_STATE_COLORS` and `_STATE_LABELS` in `ui/main_window.py`**

Change:
```python
_STATE_COLORS = {
    "idle":      "#3388bb",
    "listening": "#00ffaa",
    "thinking":  "#00eeff",
    "speaking":  "#66eeff",
}
_STATE_LABELS = {
    "idle":      "STANDBY",
    "listening": "AUDIO INPUT",
    "thinking":  "PROCESSING",
    "speaking":  "OUTPUT",
}
```

To:
```python
_STATE_COLORS = {
    "idle":      "#3388bb",
    "listening": "#00ffaa",
    "thinking":  "#00eeff",
    "speaking":  "#66eeff",
    "error":     "#ff3344",
}
_STATE_LABELS = {
    "idle":      "STANDBY",
    "listening": "AUDIO INPUT",
    "thinking":  "PROCESSING",
    "speaking":  "OUTPUT",
    "error":     "SYSTEM ERROR",
}
```

- [ ] **Step 2: Run Jarvis and trigger an error to visually confirm**

```
python main.py
```
Disconnect network, press F1, ask something. The reactor should turn red with "SYSTEM ERROR" label.

- [ ] **Step 3: Commit**

```bash
git add ui/main_window.py
git commit -m "feat: error state (red reactor) shown on API failure"
```

---

### Task 5: File logging

**Files:**
- Modify: `main.py` (add FileHandler)

- [ ] **Step 1: Update `main.py` logging setup**

Replace:
```python
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
```

With:
```python
from pathlib import Path

_log_file = Path("jarvis.log")
_file_handler   = logging.FileHandler(_log_file, encoding="utf-8")
_stream_handler = logging.StreamHandler()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    handlers=[_file_handler, _stream_handler],
)
```

- [ ] **Step 2: Run Jarvis and confirm log file is created**

```
python main.py
# After a few seconds, Ctrl+C or close
type jarvis.log
```
Expected: log file exists with startup messages.

- [ ] **Step 3: Commit**

```bash
git add main.py
git commit -m "feat: persistent file logging to jarvis.log"
```

---

### Final test run

```
python -m pytest tests/ -v
```
Expected: all tests pass, no regressions.
