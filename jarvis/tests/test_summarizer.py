# tests/test_summarizer.py
import pytest
from unittest.mock import MagicMock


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
        # On Windows sqlite3 may keep a WAL/SHM file locked briefly;
        # suppress PermissionError to avoid masking real test failures.
        try:
            os.unlink(db_path)
        except PermissionError:
            pass
