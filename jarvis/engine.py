import asyncio
import logging
from bus import EventBus
from brain.claude_client import ClaudeClient
from brain.memory import Memory
from brain.summarizer import Summarizer

logger = logging.getLogger(__name__)

MAX_TOOL_TURNS = 5


class Engine:
    def __init__(self, bus: EventBus, claude: ClaudeClient, memory: Memory,
                 speaker=None):
        self.bus     = bus
        self.claude  = claude
        self.memory  = memory
        self.speaker = speaker   # optional ref for streaming sentence buffer

    async def start(self) -> None:
        self.bus.subscribe("user_input", self._handle_input)
        await self.bus.publish("state_change", "idle")

    async def _handle_input(self, text: str) -> None:
        if not text or not text.strip():
            return

        logger.info("Input reçu : %r", text)
        self.memory.save_message("user", text)
        await self.bus.publish("state_change", "thinking")

        try:
            sentences: list[str] = []
            tool_calls: list[dict] = []

            async for item in self.claude.send_stream(text):
                if isinstance(item, str):
                    sentences.append(item)
                    if self.speaker:
                        self.speaker.add_sentence(item)
                elif isinstance(item, dict) and "tool_calls" in item:
                    tool_calls = item["tool_calls"]
                    # Clear buffered sentences — tool response will replace them
                    if self.speaker:
                        self.speaker.clear_buffer()
                    sentences.clear()

            for _ in range(MAX_TOOL_TURNS):
                if not tool_calls:
                    break
                tool_results = []
                for tc in tool_calls:
                    try:
                        handler = self.claude.registry.get_handler(tc["name"])
                        result  = await handler(tc["input"])
                    except Exception as exc:
                        result = f"Erreur outil: {exc}"
                    tool_results.append({"tool_use_id": tc["id"], "content": result})

                response_text, tool_calls = await self.claude.send_with_tool_result(
                    text, tool_calls, tool_results
                )
                if not tool_calls:
                    sentences = [response_text] if response_text else []

            response_text = " ".join(sentences) if sentences else "Je n'ai pas pu traiter ta demande, Monsieur."

        except Exception:
            logger.exception("Engine error")
            await self.bus.publish("state_change", "error")
            response_text = "Désolé Monsieur, une erreur est survenue."
            await asyncio.sleep(2)

        self.memory.save_message("assistant", response_text)
        await self._maybe_summarize()
        await self.bus.publish("jarvis_response", response_text)
        await self.bus.publish("state_change", "idle")

    async def _maybe_summarize(self) -> None:
        """Summarize oldest messages when conversation exceeds 50 entries."""
        try:
            if self.memory.count_messages() <= 50:
                return
            summarizer = Summarizer(self.claude.client, self.claude.model)
            oldest  = self.memory.get_oldest_messages(30)
            loop    = asyncio.get_running_loop()
            summary = await loop.run_in_executor(None, summarizer.summarize, oldest)
            ids     = [row[0] for row in oldest]
            if not summary:
                logger.warning("Summarizer returned empty summary — skipping deletion")
                return
            self.memory.delete_messages_by_ids(ids)
            self.memory.save_fact("memory", "conversation_summary", summary)
            logger.info("Memory summarized: %d messages condensed", len(ids))
        except Exception:
            logger.exception("Summarization failed — skipping")
