import argparse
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
from plugins.system_tools  import SystemToolsPlugin
from plugins.weather_tools import WeatherToolsPlugin
from plugins.timer_tools   import TimerToolsPlugin
from plugins.media_tools   import MediaToolsPlugin
from plugins.file_tools    import FileToolsPlugin
from ui.main_window import MainWindow
from ui.tray import Tray
from voice.listener import Listener, register_speaker
from voice.speaker import Speaker

from pathlib import Path

_log_file       = Path("jarvis.log")
_file_handler   = logging.FileHandler(_log_file, encoding="utf-8")
_stream_handler = logging.StreamHandler()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    handlers=[_file_handler, _stream_handler],
)


def load_config(path: str = "config.yaml") -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--minimized", action="store_true")
    args = parser.parse_args()

    load_dotenv()
    config = load_config()

    bus = EventBus()
    registry = ToolsRegistry()
    memory = Memory(config["memory"]["db_path"])

    SystemToolsPlugin().setup(bus, registry)
    WeatherToolsPlugin().setup(bus, registry)
    TimerToolsPlugin().setup(bus, registry)
    MediaToolsPlugin().setup(bus, registry)
    FileToolsPlugin().setup(bus, registry)

    claude = ClaudeClient(
        model=config["claude"]["model"],
        max_tokens=config["claude"]["max_tokens"],
        memory=memory,
        registry=registry,
        api_key=os.environ["GROQ_API_KEY"],
    )

    loop = asyncio.new_event_loop()
    bus.set_loop(loop)

    speaker = Speaker(bus, voice=config["voice"]["tts_voice"])
    engine  = Engine(bus, claude, memory, speaker=speaker)
    listener = Listener(
        bus=bus,
        hotkey=config["voice"]["hotkey"],
        language=config["voice"]["language"],
        device_name=config["voice"].get("device_name"),
    )
    window = MainWindow(bus, loop)
    tray = Tray(bus=bus, on_open=window.show, on_quit=lambda: os._exit(0))

    async def start_components() -> None:
        await engine.start()
        speaker.start()

    def run_loop() -> None:
        loop.run_until_complete(start_components())
        loop.run_forever()

    register_speaker(speaker)
    listener.start()
    tray.start()
    threading.Thread(target=run_loop, daemon=True, name="jarvis-asyncio").start()
    if not args.minimized:
        window.show()
    window.run()  # blocks — tkinter mainloop must run on main thread


if __name__ == "__main__":
    main()
