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
                "description": "Crée un minuteur qui notifie vocalement quand il sonne",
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
