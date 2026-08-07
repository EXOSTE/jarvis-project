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
