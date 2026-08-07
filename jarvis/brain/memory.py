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
                f"DELETE FROM conversations WHERE id IN ({placeholders})", tuple(ids)
            )
