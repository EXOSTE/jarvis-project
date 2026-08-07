import os
import tempfile
import pytest
from brain.memory import Memory


@pytest.fixture
def memory():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        path = f.name
    mem = Memory(path)
    yield mem
    try:
        os.unlink(path)
    except PermissionError:
        pass


def test_save_and_retrieve_messages(memory):
    memory.save_message("user", "hello")
    memory.save_message("assistant", "hi there")
    summary = memory.get_context_summary()
    assert "hello" in summary
    assert "hi there" in summary


def test_save_and_retrieve_facts(memory):
    memory.save_fact("user", "name", "Elone")
    summary = memory.get_context_summary()
    assert "name" in summary
    assert "Elone" in summary


def test_fact_upsert_overwrites_old_value(memory):
    memory.save_fact("user", "city", "Paris")
    memory.save_fact("user", "city", "Lyon")
    summary = memory.get_context_summary()
    assert "Lyon" in summary
    assert "Paris" not in summary


def test_empty_memory_returns_empty_string(memory):
    assert memory.get_context_summary() == ""


def test_context_respects_n_messages_limit(memory):
    for i in range(30):
        memory.save_message("user", f"message {i}")
    summary = memory.get_context_summary(n_messages=5)
    assert "message 29" in summary
    assert "message 0" not in summary
