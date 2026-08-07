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
