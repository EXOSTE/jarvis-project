import os
import subprocess
import webbrowser
from datetime import datetime

import psutil
from duckduckgo_search import DDGS

from plugins.base import BasePlugin


class SystemToolsPlugin(BasePlugin):
    name        = "system_tools"
    description = "Outils système : heure, stats, recherche web, ouverture d'apps"

    # ── apps connues sur Windows ──────────────────────────────────────────
    _APP_MAP = {
        "chrome":      "start chrome",
        "google":      "start chrome",
        "firefox":     "start firefox",
        "edge":        "start msedge",
        "vscode":      "code",
        "vs code":     "code",
        "notepad":     "notepad",
        "bloc-notes":  "notepad",
        "calculatrice": "calc",
        "calculator":  "calc",
        "explorateur": "explorer",
        "explorer":    "explorer",
        "spotify":     "start spotify",
        "discord":     "start discord",
        "obs":         "start obs64",
        "terminal":    "start wt",
        "powershell":  "start powershell",
        "word":        "start winword",
        "excel":       "start excel",
    }

    def get_tools(self) -> list[dict]:
        return [
            {
                "name": "get_datetime",
                "description": "Retourne la date et l'heure actuelles",
                "input_schema": {"type": "object", "properties": {}},
            },
            {
                "name": "get_system_stats",
                "description": "CPU, RAM, batterie et uptime de la machine",
                "input_schema": {"type": "object", "properties": {}},
            },
            {
                "name": "web_search",
                "description": "Recherche sur internet et retourne les 3 premiers résultats",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "La requête de recherche"},
                    },
                    "required": ["query"],
                },
            },
            {
                "name": "open_application",
                "description": "Ouvre une application installée ou un site web (URL)",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "target": {
                            "type": "string",
                            "description": "Nom de l'app (chrome, vscode…) ou URL complète",
                        },
                    },
                    "required": ["target"],
                },
            },
            {
                "name": "get_clipboard",
                "description": "Retourne le contenu actuel du presse-papier",
                "input_schema": {"type": "object", "properties": {}},
            },
            {
                "name": "get_active_window",
                "description": "Retourne le titre de la fenêtre active actuellement sur l'écran",
                "input_schema": {"type": "object", "properties": {}},
            },
        ]

    async def handle_tool_call(self, tool_name: str, args: dict) -> str:
        match tool_name:
            case "get_datetime":      return self._get_datetime()
            case "get_system_stats":  return self._get_system_stats()
            case "web_search":        return self._web_search(args.get("query", ""))
            case "open_application":  return self._open_application(args.get("target", ""))
            case "get_clipboard":     return self._get_clipboard()
            case "get_active_window": return self._get_active_window()
            case _:                   return f"Outil inconnu : {tool_name}"

    # ── handlers ──────────────────────────────────────────────────────────
    @staticmethod
    def _get_datetime() -> str:
        now = datetime.now()
        jours = ["lundi","mardi","mercredi","jeudi","vendredi","samedi","dimanche"]
        mois  = ["janvier","février","mars","avril","mai","juin",
                 "juillet","août","septembre","octobre","novembre","décembre"]
        return (f"{jours[now.weekday()]} {now.day} {mois[now.month-1]} {now.year}, "
                f"{now.strftime('%H:%M:%S')}")

    @staticmethod
    def _get_system_stats() -> str:
        cpu  = psutil.cpu_percent(interval=0.5)
        ram  = psutil.virtual_memory()
        disk = psutil.disk_usage("/")
        boot = datetime.fromtimestamp(psutil.boot_time())
        uptime_h = int((datetime.now() - boot).total_seconds() // 3600)

        lines = [
            f"CPU : {cpu:.0f}%",
            f"RAM : {ram.percent:.0f}% utilisée ({ram.used//1024**3:.1f}/{ram.total//1024**3:.1f} Go)",
            f"Disque C: : {disk.percent:.0f}% utilisé",
            f"Uptime : {uptime_h}h",
        ]
        battery = psutil.sensors_battery()
        if battery:
            status = "en charge" if battery.power_plugged else "sur batterie"
            lines.append(f"Batterie : {battery.percent:.0f}% ({status})")
        return " | ".join(lines)

    @staticmethod
    def _web_search(query: str) -> str:
        if not query:
            return "Requête vide."
        try:
            results = list(DDGS().text(query, max_results=3))
            if not results:
                return "Aucun résultat trouvé."
            parts = []
            for r in results:
                parts.append(f"• {r['title']}: {r['body'][:200]}")
            return "\n".join(parts)
        except Exception as e:
            return f"Erreur de recherche : {e}"

    @classmethod
    def _open_application(cls, target: str) -> str:
        if not target:
            return "Cible vide."
        # URL
        if target.startswith(("http://", "https://", "www.")):
            url = target if target.startswith("http") else "https://" + target
            webbrowser.open(url)
            return f"Ouverture de {url} dans le navigateur."
        # App connue
        key = target.lower().strip()
        cmd = cls._APP_MAP.get(key)
        if cmd:
            subprocess.Popen(cmd, shell=True)
            return f"{target} lancé."
        # Tentative directe
        try:
            os.startfile(target)
            return f"{target} ouvert."
        except Exception:
            try:
                subprocess.Popen(target, shell=True)
                return f"Commande '{target}' exécutée."
            except Exception as e:
                return f"Impossible d'ouvrir '{target}' : {e}"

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

    @staticmethod
    def _get_clipboard() -> str:
        try:
            import tkinter as tk
            root = tk.Tk()
            root.withdraw()
            content = root.clipboard_get()
            root.destroy()
            return content or "(presse-papier vide)"
        except Exception as e:
            return f"Erreur clipboard : {e}"
