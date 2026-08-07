import sys
import threading
import winreg
from typing import Callable

import pystray
from PIL import Image, ImageDraw

_STATE_COLORS = {
    "idle":      (80,  80,  80),
    "listening": (0,  200,  0),
    "thinking":  (255, 165,  0),
    "speaking":  (30,  120, 255),
}

_REG_KEY  = r"Software\Microsoft\Windows\CurrentVersion\Run"
_REG_NAME = "Jarvis"


def _make_icon_image(state: str) -> Image.Image:
    color = _STATE_COLORS.get(state, (80, 80, 80))
    img  = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse([4, 4, 60, 60], fill=color)
    return img


def _autostart_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _REG_KEY) as key:
            winreg.QueryValueEx(key, _REG_NAME)
            return True
    except FileNotFoundError:
        return False


def _set_autostart(enable: bool) -> None:
    exe  = sys.executable.replace("python.exe", "pythonw.exe")
    path = __file__.replace("\\ui\\tray.py", "\\main.py").replace("/ui/tray.py", "/main.py")
    cmd  = f'"{exe}" "{path}" --minimized'
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _REG_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enable:
            winreg.SetValueEx(key, _REG_NAME, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(key, _REG_NAME)
            except FileNotFoundError:
                pass


class Tray:
    def __init__(self, bus, on_open: Callable, on_quit: Callable):
        self.bus     = bus
        self.on_open = on_open
        self.on_quit = on_quit
        self._icon: pystray.Icon | None = None

    def start(self) -> None:
        self.bus.subscribe("state_change", self._on_state_change)
        self._icon = pystray.Icon(
            "jarvis",
            _make_icon_image("idle"),
            "Jarvis",
            self._build_menu(),
        )
        threading.Thread(target=self._icon.run, daemon=True, name="jarvis-tray").start()

    def _build_menu(self) -> pystray.Menu:
        return pystray.Menu(
            pystray.MenuItem("Ouvrir Jarvis",         lambda icon, item: self.on_open()),
            pystray.MenuItem(
                "Démarrage automatique",
                lambda icon, item: self._toggle_autostart(),
                checked=lambda item: _autostart_enabled(),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quitter",               lambda icon, item: self.on_quit()),
        )

    def _toggle_autostart(self) -> None:
        _set_autostart(not _autostart_enabled())

    def _on_state_change(self, state: str) -> None:
        if self._icon:
            self._icon.icon = _make_icon_image(state)
