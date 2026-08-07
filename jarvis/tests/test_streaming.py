# tests/test_streaming.py
import asyncio
import pytest
from unittest.mock import MagicMock, AsyncMock


def test_sentence_extraction():
    """Sentence splitter yields complete sentences from a streaming buffer."""
    chunks = [
        "Bien sûr ",
        "Monsieur. ",
        "Il fait beau ",
        "aujourd'hui! ",
        "La température est de 18°C.",
    ]
    buffer = ""
    sentences = []
    SEPS = (". ", "! ", "? ", ".\n", "!\n", "?\n")

    def _extract(buf):
        out = []
        while True:
            best_pos, best_end = -1, -1
            for sep in SEPS:
                pos = buf.find(sep)
                if pos != -1 and (best_pos == -1 or pos < best_pos):
                    best_pos = pos
                    best_end = pos + len(sep)
            if best_pos == -1:
                break
            out.append(buf[:best_end].strip())
            buf = buf[best_end:]
        return out, buf

    for chunk in chunks:
        buffer += chunk
        found, buffer = _extract(buffer)
        sentences.extend(found)

    if buffer.strip():
        sentences.append(buffer.strip())

    assert len(sentences) == 3
    assert sentences[0] == "Bien sûr Monsieur."
    assert sentences[1] == "Il fait beau aujourd'hui!"
    assert sentences[2] == "La température est de 18°C."


@pytest.mark.asyncio
async def test_speaker_uses_buffered_sentences():
    """Speaker drains sentence buffer instead of re-speaking full text."""
    from voice.speaker import Speaker
    from bus import EventBus

    loop = asyncio.get_running_loop()
    bus = EventBus()
    bus.set_loop(loop)

    spoken = []

    speaker = Speaker(bus, voice="fr-FR-HenriNeural")

    async def fake_speak_one(text):
        spoken.append(text)

    speaker._speak_one = fake_speak_one

    speaker.add_sentence("Première phrase.")
    speaker.add_sentence("Deuxième phrase.")

    await speaker._speak("full text ignored")

    assert spoken == ["Première phrase.", "Deuxième phrase."]
