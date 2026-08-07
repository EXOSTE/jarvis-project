import asyncio
import io
import logging

import edge_tts
import sounddevice as sd
import soundfile as sf

logger = logging.getLogger(__name__)


class Speaker:
    def __init__(self, bus, voice: str = "fr-FR-HenriNeural"):
        self.bus              = bus
        self.voice            = voice
        self._interrupted     = False
        self._sentence_buffer: list[str] = []

    def start(self) -> None:
        self.bus.subscribe("jarvis_response", self._speak)

    def interrupt(self) -> None:
        """Called directly from keyboard thread — no asyncio delay.
        Setting a bool is atomic in CPython (GIL); safe to write from any thread.
        """
        self._interrupted = True
        self._sentence_buffer.clear()
        sd.stop()

    def add_sentence(self, sentence: str) -> None:
        """Called from engine during LLM streaming to pre-buffer sentences."""
        self._sentence_buffer.append(sentence)

    def clear_buffer(self) -> None:
        """Clear the pre-buffered sentences (called by engine when tool calls override streaming)."""
        self._sentence_buffer.clear()

    async def _speak(self, text: str) -> None:
        self._interrupted = False
        await self.bus.publish("state_change", "speaking")
        try:
            # Use pre-buffered sentences from streaming (if any), else fall back to full text
            sentences = self._sentence_buffer.copy() if self._sentence_buffer else [text]
            self._sentence_buffer.clear()
            for sentence in sentences:
                if self._interrupted:
                    break
                if not sentence.strip():
                    continue
                await self._speak_one(sentence)
        except Exception:
            logger.exception("TTS error")
        finally:
            if not self._interrupted:
                await self.bus.publish("state_change", "idle")

    async def _speak_one(self, text: str) -> None:
        communicate  = edge_tts.Communicate(text, self.voice)
        audio_bytes  = b""
        async for chunk in communicate.stream():
            if self._interrupted:
                return
            if chunk["type"] == "audio":
                audio_bytes += chunk["data"]
        if self._interrupted or not audio_bytes:
            return
        buf  = io.BytesIO(audio_bytes)
        data, samplerate = sf.read(buf, dtype="float32")
        sd.play(data, samplerate)
        await asyncio.get_running_loop().run_in_executor(None, sd.wait)
