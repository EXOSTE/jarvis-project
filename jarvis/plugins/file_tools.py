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
