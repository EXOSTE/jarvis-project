import io
import logging
import os
import threading

import keyboard
import numpy as np
import sounddevice as sd
import soundfile as sf
from openai import OpenAI

# référence globale vers le Speaker pour l'interrompre directement
_speaker_ref = None


def register_speaker(speaker) -> None:
    global _speaker_ref
    _speaker_ref = speaker

logger = logging.getLogger(__name__)

WHISPER_SAMPLE_RATE = 16000  # taux cible pour Whisper (dans le WAV)
MIN_DURATION        = 0.2   # secondes minimum pour déclencher


class Listener:
    def __init__(self, bus, hotkey: str = "f1", language: str = "fr",
                 device_name: str | None = None, **_ignored):
        self.bus         = bus
        self.hotkey      = hotkey
        self.language    = language
        self._device, self._channels = self._find_device(device_name)
        self._running    = False
        self._recording  = False
        self._lock       = threading.Lock()  # prevents double-fire from keyboard lib
        self._chunks: list = []
        self._stream: sd.InputStream | None = None
        self._record_rate: int = WHISPER_SAMPLE_RATE  # set dynamically per session
        self._client    = OpenAI(
            base_url="https://api.groq.com/openai/v1",
            api_key=os.environ["GROQ_API_KEY"],
        )

    @staticmethod
    def _find_device(name: str | None) -> tuple[int | None, int]:
        """Return (device_index, channel_count). Prefer devices with higher channel count."""
        if not name:
            dev = sd.query_devices(kind='input')
            return None, max(1, dev['max_input_channels'])
        name_lower = name.lower()
        best_idx, best_ch = None, 1
        for i, dev in enumerate(sd.query_devices()):
            if (dev['max_input_channels'] > 0
                    and name_lower in dev['name'].lower()):
                if best_idx is None or dev['max_input_channels'] > best_ch:
                    best_idx = i
                    best_ch  = dev['max_input_channels']
        if best_idx is None:
            logger.warning("Périphérique '%s' introuvable — utilisation du défaut", name)
            dev = sd.query_devices(kind='input')
            return None, max(1, dev['max_input_channels'])
        return best_idx, best_ch

    def start(self) -> None:
        self._running = True
        keyboard.on_press_key(self.hotkey,   self._on_press)
        keyboard.on_release_key(self.hotkey, self._on_release)
        logger.info("Listener ready — maintiens %s pour parler", self.hotkey.upper())
        try:
            if self._device is not None:
                dev = sd.query_devices(self._device)
                logger.info("Microphone [%d] : %s (%.0f Hz)",
                            self._device, dev['name'], dev['default_samplerate'])
            else:
                dev = sd.query_devices(kind='input')
                logger.info("Microphone défaut : %s (%.0f Hz)",
                            dev['name'], dev['default_samplerate'])
        except Exception:
            logger.exception("Impossible de détecter le microphone")

    def stop(self) -> None:
        self._running = False
        keyboard.unhook_all()

    # ── press : start recording + interrupt ongoing speech ────────────────
    def _on_press(self, _event) -> None:
        if not self._running:
            return
        if not self._lock.acquire(blocking=False):
            return  # already handling a press event
        if self._recording:
            self._lock.release()
            return
        logger.info("%s appuyé — début enregistrement", self.hotkey.upper())
        # Interrompt la TTS en cours (sd.stop() appelé dedans)
        if _speaker_ref is not None:
            _speaker_ref.interrupt()
        self._recording = True
        self._chunks    = []
        try:
            self._stream = sd.InputStream(
                device=self._device,        # None = system default
                channels=self._channels,    # native channel count (4 for Intel mic array)
                dtype="float32",
                callback=self._audio_callback,
            )
            self._stream.start()
            self._record_rate = int(self._stream.samplerate)
            logger.info("Enregistrement [%s] %dch à %d Hz",
                        self._device if self._device is not None else "défaut",
                        self._channels, self._record_rate)
        except Exception:
            logger.exception("Impossible d'ouvrir le microphone")
            self._recording = False
            self._stream    = None
            self._lock.release()
            return
        self._lock.release()
        self.bus.publish_threadsafe("state_change", "listening")

    # ── release : stop + transcribe ───────────────────────────────────────
    def _on_release(self, _event) -> None:
        if not self._recording:
            return
        self._recording = False
        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None

        if not self._chunks:
            logger.warning("Aucun chunk audio capturé — microphone muet ?")
            self.bus.publish_threadsafe("state_change", "idle")
            return

        audio = np.concatenate(self._chunks)   # shape: (frames, channels) or (frames,)
        mono  = audio.mean(axis=1) if audio.ndim > 1 else audio.flatten()
        duration  = len(mono) / self._record_rate
        amplitude = float(np.abs(mono).max())
        logger.info("Audio capturé : %.2fs, amplitude max=%.4f", duration, amplitude)

        if duration < MIN_DURATION:
            logger.warning("Trop court (%.2fs < %.2fs) — ignoré", duration, MIN_DURATION)
            self.bus.publish_threadsafe("state_change", "idle")
            return
        if amplitude < 0.001:
            logger.warning("Amplitude trop faible (%.4f) — microphone silencieux ?", amplitude)
            self.bus.publish_threadsafe("state_change", "idle")
            return

        threading.Thread(target=self._transcribe, args=(mono,),
                         daemon=True, name="jarvis-transcribe").start()

    # ── audio stream callback ─────────────────────────────────────────────
    def _audio_callback(self, indata, frames, time, status) -> None:
        self._chunks.append(indata.copy())

    # ── transcription via Groq Whisper large-v3-turbo ─────────────────────
    def _transcribe(self, audio: np.ndarray) -> None:
        try:
            buf = io.BytesIO()
            sf.write(buf, audio, self._record_rate, format="WAV", subtype="PCM_16")
            buf.seek(0)
            result = self._client.audio.transcriptions.create(
                file=("audio.wav", buf.read(), "audio/wav"),
                model="whisper-large-v3-turbo",
                language=self.language,
            )
            text = result.text.strip()
        except Exception:
            logger.exception("Groq Whisper error")
            self.bus.publish_threadsafe("state_change", "idle")
            return

        if text:
            logger.info(f"Transcribed: {text!r}")
            self.bus.publish_threadsafe("user_input", text)
        else:
            self.bus.publish_threadsafe("state_change", "idle")
