# Jarvis Tool Ecosystem Expansion — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give Jarvis 5 new real capabilities: live weather, timers/reminders, volume & media control, file operations, and active window awareness.

**Architecture:** Each tool is a new `BasePlugin` subclass. All plugins are registered in `main.py`. Tools communicate back to the user through the existing event bus (`jarvis_response`) where needed (e.g., timer rings). No changes needed to `engine.py`, `claude_client.py`, or the UI.

**Tech Stack:** `urllib.request` (weather/wttr.in), `threading.Timer` (timers), `pycaw` + `comtypes` (Windows volume), `pathlib` (file ops), `pygetwindow` (active window)

**Install first:**
```
pip install pycaw comtypes pygetwindow
```

---

## File Map

| Action | File | Responsibility |
|--------|------|----------------|
| Create | `plugins/weather_tools.py` | `get_weather` tool via wttr.in |
| Create | `plugins/timer_tools.py` | `set_timer`, `cancel_timer`, `list_timers` tools |
| Create | `plugins/media_tools.py` | `set_volume`, `get_volume`, `media_control` tools |
| Create | `plugins/file_tools.py` | `read_file`, `write_file`, `list_directory` tools |
| Modify | `plugins/system_tools.py` | Add `get_active_window` tool |
| Modify | `main.py` | Register all 4 new plugins |
| Create | `tests/test_weather_tools.py` | Weather tool unit tests |
| Create | `tests/test_timer_tools.py` | Timer tool unit tests |
| Create | `tests/test_file_tools.py` | File tool unit tests |

---

### Task 1: Weather tool

**Files:**
- Create: `plugins/weather_tools.py`
- Test: `tests/test_weather_tools.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_weather_tools.py
import json
from unittest.mock import patch, MagicMock
import pytest

SAMPLE_RESPONSE = json.dumps({
    "current_condition": [{
        "temp_C": "18",
        "FeelsLikeC": "16",
        "humidity": "72",
        "weatherDesc": [{"value": "Partly Cloudy"}],
        "lang_fr": [{"value": "Partiellement nuageux"}],
    }]
}).encode()

def test_get_weather_returns_french_description():
    from plugins.weather_tools import WeatherToolsPlugin
    plugin = WeatherToolsPlugin()
    
    mock_resp = MagicMock()
    mock_resp.read.return_value = SAMPLE_RESPONSE
    mock_resp.__enter__ = lambda s: s
    mock_resp.__exit__ = MagicMock(return_value=False)

    with patch("urllib.request.urlopen", return_value=mock_resp):
        import asyncio
        result = asyncio.run(plugin.handle_tool_call("get_weather", {"location": "Paris"}))

    assert "Paris" in result
    assert "18°C" in result
    assert "Partiellement" in result

def test_get_weather_fallback_english_desc():
    """Falls back to English desc if lang_fr missing."""
    from plugins.weather_tools import WeatherToolsPlugin
    plugin = WeatherToolsPlugin()

    data = json.dumps({
        "current_condition": [{
            "temp_C": "10",
            "FeelsLikeC": "8",
            "humidity": "80",
            "weatherDesc": [{"value": "Rainy"}],
        }]
    }).encode()

    mock_resp = MagicMock()
    mock_resp.read.return_value = data
    mock_resp.__enter__ = lambda s: s
    mock_resp.__exit__ = MagicMock(return_value=False)

    with patch("urllib.request.urlopen", return_value=mock_resp):
        import asyncio
        result = asyncio.run(plugin.handle_tool_call("get_weather", {"location": "London"}))

    assert "10°C" in result
    assert "Rainy" in result

def test_get_weather_network_error():
    from plugins.weather_tools import WeatherToolsPlugin
    plugin = WeatherToolsPlugin()

    with patch("urllib.request.urlopen", side_effect=Exception("timeout")):
        import asyncio
        result = asyncio.run(plugin.handle_tool_call("get_weather", {"location": "Paris"}))

    assert "Erreur" in result or "indisponible" in result.lower()
```

- [ ] **Step 2: Run test to verify it fails**

```
python -m pytest tests/test_weather_tools.py -v
```
Expected: FAIL — `plugins/weather_tools.py` doesn't exist.

- [ ] **Step 3: Create `plugins/weather_tools.py`**

```python
import json
import urllib.parse
import urllib.request
from plugins.base import BasePlugin


class WeatherToolsPlugin(BasePlugin):
    name        = "weather_tools"
    description = "Météo en temps réel via wttr.in"

    def get_tools(self) -> list[dict]:
        return [
            {
                "name": "get_weather",
                "description": "Retourne la météo actuelle pour une ville",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "location": {
                            "type": "string",
                            "description": "Ville ou lieu (ex: Paris, Lyon, New York)",
                        },
                    },
                    "required": ["location"],
                },
            }
        ]

    async def handle_tool_call(self, tool_name: str, args: dict) -> str:
        if tool_name == "get_weather":
            return self._get_weather(args.get("location", "Paris"))
        return f"Outil inconnu : {tool_name}"

    @staticmethod
    def _get_weather(location: str) -> str:
        try:
            url = f"https://wttr.in/{urllib.parse.quote(location)}?format=j1"
            with urllib.request.urlopen(url, timeout=6) as resp:
                data = json.loads(resp.read())

            current  = data["current_condition"][0]
            lang_fr  = current.get("lang_fr")
            desc     = (lang_fr or current.get("weatherDesc") or [{"value": "N/A"}])[0]["value"]
            temp     = current["temp_C"]
            feels    = current["FeelsLikeC"]
            humidity = current["humidity"]
            return (
                f"{location} : {desc}, {temp}°C "
                f"(ressenti {feels}°C), humidité {humidity}%"
            )
        except Exception as e:
            return f"Météo indisponible pour '{location}' : {e}"
```

- [ ] **Step 4: Run tests**

```
python -m pytest tests/test_weather_tools.py -v
```
Expected: all 3 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add plugins/weather_tools.py tests/test_weather_tools.py
git commit -m "feat: weather tool via wttr.in (no API key required)"
```

---

### Task 2: Timer / reminder tool

**Files:**
- Create: `plugins/timer_tools.py`
- Test: `tests/test_timer_tools.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_timer_tools.py
import asyncio
import pytest
from unittest.mock import MagicMock


@pytest.mark.asyncio
async def test_set_timer_returns_confirmation():
    from plugins.timer_tools import TimerToolsPlugin
    from bus import EventBus

    loop = asyncio.get_event_loop()
    bus  = EventBus()
    bus.set_loop(loop)
    plugin = TimerToolsPlugin()
    plugin.setup(bus, MagicMock())

    result = await plugin.handle_tool_call(
        "set_timer", {"duration_seconds": 60, "label": "café"}
    )
    assert "café" in result
    assert "60" in result or "1 minute" in result


@pytest.mark.asyncio
async def test_list_timers_shows_active():
    from plugins.timer_tools import TimerToolsPlugin
    from bus import EventBus

    loop = asyncio.get_event_loop()
    bus  = EventBus()
    bus.set_loop(loop)
    plugin = TimerToolsPlugin()
    plugin.setup(bus, MagicMock())

    await plugin.handle_tool_call("set_timer", {"duration_seconds": 300, "label": "réunion"})
    result = await plugin.handle_tool_call("list_timers", {})
    assert "réunion" in result


@pytest.mark.asyncio
async def test_cancel_timer():
    from plugins.timer_tools import TimerToolsPlugin
    from bus import EventBus

    loop = asyncio.get_event_loop()
    bus  = EventBus()
    bus.set_loop(loop)
    plugin = TimerToolsPlugin()
    plugin.setup(bus, MagicMock())

    await plugin.handle_tool_call("set_timer", {"duration_seconds": 300, "label": "test"})
    result = await plugin.handle_tool_call("cancel_timer", {"label": "test"})
    assert "annulé" in result.lower() or "annulé" in result

    list_result = await plugin.handle_tool_call("list_timers", {})
    assert "test" not in list_result
```

- [ ] **Step 2: Run test to verify it fails**

```
python -m pytest tests/test_timer_tools.py -v
```
Expected: FAIL — `plugins/timer_tools.py` doesn't exist.

- [ ] **Step 3: Create `plugins/timer_tools.py`**

```python
import threading
from plugins.base import BasePlugin


class TimerToolsPlugin(BasePlugin):
    name        = "timer_tools"
    description = "Minuteurs et rappels vocaux"

    def __init__(self):
        self._timers: dict[str, threading.Timer] = {}
        self._bus = None

    def setup(self, bus, registry) -> None:
        self._bus = bus
        super().setup(bus, registry)

    def get_tools(self) -> list[dict]:
        return [
            {
                "name": "set_timer",
                "description": "Crée un minuteur qui notifie quand il sonne",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "duration_seconds": {
                            "type": "integer",
                            "description": "Durée en secondes",
                        },
                        "label": {
                            "type": "string",
                            "description": "Nom du minuteur (ex: café, réunion)",
                        },
                    },
                    "required": ["duration_seconds", "label"],
                },
            },
            {
                "name": "cancel_timer",
                "description": "Annule un minuteur en cours",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "label": {"type": "string", "description": "Nom du minuteur à annuler"},
                    },
                    "required": ["label"],
                },
            },
            {
                "name": "list_timers",
                "description": "Liste les minuteurs actifs",
                "input_schema": {"type": "object", "properties": {}},
            },
        ]

    async def handle_tool_call(self, tool_name: str, args: dict) -> str:
        match tool_name:
            case "set_timer":    return self._set_timer(args["duration_seconds"], args["label"])
            case "cancel_timer": return self._cancel_timer(args["label"])
            case "list_timers":  return self._list_timers()
            case _:              return f"Outil inconnu : {tool_name}"

    def _set_timer(self, duration: int, label: str) -> str:
        if label in self._timers:
            self._timers[label].cancel()

        def _ring():
            self._timers.pop(label, None)
            if self._bus:
                self._bus.publish_threadsafe(
                    "jarvis_response",
                    f"Monsieur, votre minuteur '{label}' vient de sonner.",
                )

        t = threading.Timer(duration, _ring)
        t.daemon = True
        self._timers[label] = t
        t.start()

        mins, secs = divmod(duration, 60)
        if mins:
            duration_str = f"{mins} minute{'s' if mins > 1 else ''}" + (f" {secs}s" if secs else "")
        else:
            duration_str = f"{secs} seconde{'s' if secs > 1 else ''}"

        return f"Minuteur '{label}' réglé pour {duration_str}."

    def _cancel_timer(self, label: str) -> str:
        timer = self._timers.pop(label, None)
        if timer:
            timer.cancel()
            return f"Minuteur '{label}' annulé."
        return f"Aucun minuteur nommé '{label}' trouvé."

    def _list_timers(self) -> str:
        if not self._timers:
            return "Aucun minuteur actif."
        return "Minuteurs actifs : " + ", ".join(self._timers.keys())
```

- [ ] **Step 4: Run tests**

```
python -m pytest tests/test_timer_tools.py -v
```
Expected: all 3 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add plugins/timer_tools.py tests/test_timer_tools.py
git commit -m "feat: timer tool with spoken alarm via event bus"
```

---

### Task 3: Volume & media control tool

**Files:**
- Create: `plugins/media_tools.py`

Note: `pycaw` only works on Windows with a real audio device. Tests mock the pycaw calls.

- [ ] **Step 1: Write the test**

```python
# tests/test_media_tools.py
import pytest
from unittest.mock import patch, MagicMock

@pytest.mark.asyncio
async def test_set_volume_calls_pycaw():
    from plugins.media_tools import MediaToolsPlugin
    plugin = MediaToolsPlugin()

    mock_volume = MagicMock()
    with patch("plugins.media_tools.MediaToolsPlugin._get_volume_interface",
               return_value=mock_volume):
        result = await plugin.handle_tool_call("set_volume", {"level": 50})

    mock_volume.SetMasterVolumeLevelScalar.assert_called_once_with(0.5, None)
    assert "50" in result

@pytest.mark.asyncio
async def test_media_control_sends_key():
    from plugins.media_tools import MediaToolsPlugin
    plugin = MediaToolsPlugin()

    with patch("keyboard.send") as mock_send:
        result = await plugin.handle_tool_call("media_control", {"action": "play_pause"})

    mock_send.assert_called_once_with("play/pause media")
    assert "play_pause" in result

@pytest.mark.asyncio
async def test_unknown_media_action():
    from plugins.media_tools import MediaToolsPlugin
    plugin = MediaToolsPlugin()

    result = await plugin.handle_tool_call("media_control", {"action": "teleport"})
    assert "inconnu" in result.lower() or "inconnu" in result
```

- [ ] **Step 2: Run test to verify it fails**

```
python -m pytest tests/test_media_tools.py -v
```
Expected: FAIL — `plugins/media_tools.py` doesn't exist.

- [ ] **Step 3: Create `plugins/media_tools.py`**

```python
import logging
from plugins.base import BasePlugin

logger = logging.getLogger(__name__)

_MEDIA_KEYS = {
    "play_pause": "play/pause media",
    "next":       "next track",
    "previous":   "previous track",
    "mute":       "volume mute",
}


class MediaToolsPlugin(BasePlugin):
    name        = "media_tools"
    description = "Contrôle du volume et des médias Windows"

    def get_tools(self) -> list[dict]:
        return [
            {
                "name": "set_volume",
                "description": "Règle le volume système entre 0 et 100",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "level": {
                            "type": "integer",
                            "description": "Niveau de volume de 0 (muet) à 100 (max)",
                        },
                    },
                    "required": ["level"],
                },
            },
            {
                "name": "get_volume",
                "description": "Retourne le niveau de volume actuel",
                "input_schema": {"type": "object", "properties": {}},
            },
            {
                "name": "media_control",
                "description": "Contrôle la lecture média : play_pause, next, previous, mute",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "action": {
                            "type": "string",
                            "enum": ["play_pause", "next", "previous", "mute"],
                            "description": "Action à effectuer",
                        },
                    },
                    "required": ["action"],
                },
            },
        ]

    async def handle_tool_call(self, tool_name: str, args: dict) -> str:
        match tool_name:
            case "set_volume":    return self._set_volume(args.get("level", 50))
            case "get_volume":    return self._get_volume()
            case "media_control": return self._media_control(args.get("action", ""))
            case _:               return f"Outil inconnu : {tool_name}"

    def _get_volume_interface(self):
        from ctypes import cast, POINTER
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
        devices   = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        return cast(interface, POINTER(IAudioEndpointVolume))

    def _set_volume(self, level: int) -> str:
        try:
            vol    = self._get_volume_interface()
            scalar = max(0.0, min(1.0, level / 100.0))
            vol.SetMasterVolumeLevelScalar(scalar, None)
            return f"Volume réglé à {level}%."
        except Exception as e:
            return f"Erreur volume : {e}"

    def _get_volume(self) -> str:
        try:
            vol    = self._get_volume_interface()
            scalar = vol.GetMasterVolumeLevelScalar()
            return f"Volume actuel : {int(scalar * 100)}%."
        except Exception as e:
            return f"Erreur volume : {e}"

    @staticmethod
    def _media_control(action: str) -> str:
        key = _MEDIA_KEYS.get(action)
        if not key:
            return f"Action '{action}' inconnue. Options : {', '.join(_MEDIA_KEYS)}."
        try:
            import keyboard
            keyboard.send(key)
            return f"Commande média '{action}' exécutée."
        except Exception as e:
            return f"Erreur contrôle média : {e}"
```

- [ ] **Step 4: Run tests**

```
python -m pytest tests/test_media_tools.py -v
```
Expected: all 3 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add plugins/media_tools.py tests/test_media_tools.py
git commit -m "feat: volume control and media keys (play/pause/next/mute)"
```

---

### Task 4: File operations tool

**Files:**
- Create: `plugins/file_tools.py`
- Test: `tests/test_file_tools.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_file_tools.py
import asyncio
import os
import tempfile
import pytest


@pytest.mark.asyncio
async def test_write_and_read_file():
    from plugins.file_tools import FileToolsPlugin
    plugin = FileToolsPlugin()

    with tempfile.TemporaryDirectory() as tmpdir:
        path = os.path.join(tmpdir, "test.txt")
        write_result = await plugin.handle_tool_call(
            "write_file", {"path": path, "content": "Bonjour Jarvis"}
        )
        assert "écrit" in write_result or "Bonjour" in write_result

        read_result = await plugin.handle_tool_call("read_file", {"path": path})
        assert "Bonjour Jarvis" in read_result


@pytest.mark.asyncio
async def test_list_directory():
    from plugins.file_tools import FileToolsPlugin
    plugin = FileToolsPlugin()

    with tempfile.TemporaryDirectory() as tmpdir:
        open(os.path.join(tmpdir, "fichier.txt"), "w").close()
        os.mkdir(os.path.join(tmpdir, "sous_dossier"))

        result = await plugin.handle_tool_call("list_directory", {"path": tmpdir})
        assert "fichier.txt" in result
        assert "sous_dossier" in result


@pytest.mark.asyncio
async def test_read_nonexistent_file():
    from plugins.file_tools import FileToolsPlugin
    plugin = FileToolsPlugin()

    result = await plugin.handle_tool_call("read_file", {"path": "/nonexistent/file.txt"})
    assert "introuvable" in result.lower() or "not found" in result.lower()


@pytest.mark.asyncio
async def test_read_file_too_large(tmp_path):
    from plugins.file_tools import FileToolsPlugin
    plugin = FileToolsPlugin()

    large_file = tmp_path / "huge.txt"
    large_file.write_bytes(b"x" * 100_001)

    result = await plugin.handle_tool_call("read_file", {"path": str(large_file)})
    assert "trop grand" in result or "too large" in result.lower()
```

- [ ] **Step 2: Run test to verify it fails**

```
python -m pytest tests/test_file_tools.py -v
```
Expected: FAIL — `plugins/file_tools.py` doesn't exist.

- [ ] **Step 3: Create `plugins/file_tools.py`**

```python
from pathlib import Path
from plugins.base import BasePlugin

MAX_FILE_SIZE = 100_000  # 100 KB


class FileToolsPlugin(BasePlugin):
    name        = "file_tools"
    description = "Lecture, écriture et liste de fichiers sur le PC"

    def get_tools(self) -> list[dict]:
        return [
            {
                "name": "read_file",
                "description": "Lit le contenu d'un fichier texte",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Chemin absolu ou relatif du fichier"},
                    },
                    "required": ["path"],
                },
            },
            {
                "name": "write_file",
                "description": "Crée ou écrase un fichier avec le contenu fourni",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "path":    {"type": "string", "description": "Chemin du fichier"},
                        "content": {"type": "string", "description": "Contenu à écrire"},
                    },
                    "required": ["path", "content"],
                },
            },
            {
                "name": "list_directory",
                "description": "Liste le contenu d'un dossier",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Chemin du dossier"},
                    },
                    "required": ["path"],
                },
            },
        ]

    async def handle_tool_call(self, tool_name: str, args: dict) -> str:
        match tool_name:
            case "read_file":      return self._read_file(args.get("path", ""))
            case "write_file":     return self._write_file(args.get("path", ""), args.get("content", ""))
            case "list_directory": return self._list_directory(args.get("path", ""))
            case _:                return f"Outil inconnu : {tool_name}"

    @staticmethod
    def _read_file(path: str) -> str:
        p = Path(path).expanduser()
        if not p.exists():
            return f"Fichier introuvable : {path}"
        if not p.is_file():
            return f"Ce chemin n'est pas un fichier : {path}"
        if p.stat().st_size > MAX_FILE_SIZE:
            return f"Fichier trop grand ({p.stat().st_size:,} octets). Limite : {MAX_FILE_SIZE:,} octets."
        return p.read_text(encoding="utf-8", errors="replace")

    @staticmethod
    def _write_file(path: str, content: str) -> str:
        p = Path(path).expanduser()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return f"Fichier '{p.name}' écrit ({len(content)} caractères)."

    @staticmethod
    def _list_directory(path: str) -> str:
        p = Path(path).expanduser()
        if not p.exists():
            return f"Dossier introuvable : {path}"
        if not p.is_dir():
            return f"Ce chemin n'est pas un dossier : {path}"
        items = list(p.iterdir())
        dirs  = sorted(i.name for i in items if i.is_dir())
        files = sorted(i.name for i in items if i.is_file())
        parts = []
        if dirs:
            parts.append(f"Dossiers ({len(dirs)}) : {', '.join(dirs)}")
        if files:
            parts.append(f"Fichiers ({len(files)}) : {', '.join(files)}")
        return "\n".join(parts) if parts else "Dossier vide."
```

- [ ] **Step 4: Run tests**

```
python -m pytest tests/test_file_tools.py -v
```
Expected: all 4 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add plugins/file_tools.py tests/test_file_tools.py
git commit -m "feat: file operations tool (read/write/list, 100KB limit)"
```

---

### Task 5: Active window context tool

**Files:**
- Modify: `plugins/system_tools.py` (add `get_active_window`)

- [ ] **Step 1: Add `get_active_window` to `system_tools.py`**

In `get_tools()`, add after `get_clipboard`:
```python
{
    "name": "get_active_window",
    "description": "Retourne le titre de la fenêtre active actuellement sur l'écran",
    "input_schema": {"type": "object", "properties": {}},
},
```

In `handle_tool_call()`, add:
```python
case "get_active_window": return self._get_active_window()
```

Add the static method:
```python
@staticmethod
def _get_active_window() -> str:
    try:
        import pygetwindow as gw
        win = gw.getActiveWindow()
        if win and win.title:
            return f"Fenêtre active : '{win.title}'"
        return "Aucune fenêtre active détectée."
    except Exception as e:
        return f"Erreur fenêtre active : {e}"
```

- [ ] **Step 2: Manually test in Jarvis**

```
python main.py
```
Press F1 and say: "Quelle application j'utilise en ce moment ?"
Expected: Jarvis names the active window.

- [ ] **Step 3: Commit**

```bash
git add plugins/system_tools.py
git commit -m "feat: get_active_window tool — Jarvis knows what app you're using"
```

---

### Task 6: Register all new plugins in `main.py`

**Files:**
- Modify: `main.py`

- [ ] **Step 1: Update imports and plugin setup in `main.py`**

Add imports after `from plugins.system_tools import SystemToolsPlugin`:
```python
from plugins.weather_tools import WeatherToolsPlugin
from plugins.timer_tools   import TimerToolsPlugin
from plugins.media_tools   import MediaToolsPlugin
from plugins.file_tools    import FileToolsPlugin
```

In `main()`, after `SystemToolsPlugin().setup(bus, registry)`, add:
```python
    WeatherToolsPlugin().setup(bus, registry)
    TimerToolsPlugin().setup(bus, registry)
    MediaToolsPlugin().setup(bus, registry)
    FileToolsPlugin().setup(bus, registry)
```

- [ ] **Step 2: Run Jarvis and test all tools**

```
python main.py
```

Test each tool by speaking:
- "Quelle est la météo à Paris ?" → weather tool fires
- "Mets un minuteur de 10 secondes appelé test" → timer set; rings after 10s
- "Règle le volume à 60 percent" → volume changes
- "Liste le contenu de mon bureau" → `list_directory` on Desktop path
- "Quelle application j'utilise ?" → active window

- [ ] **Step 3: Commit**

```bash
git add main.py
git commit -m "feat: register weather, timer, media, file, and window tools"
```

---

### Final test run

```
python -m pytest tests/ -v
```
Expected: all tests pass.
