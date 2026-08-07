import asyncio
import json
import threading
from openai import OpenAI
from .memory import Memory
from .tools_registry import ToolsRegistry


class ClaudeClient:
    def __init__(self, model: str, max_tokens: int, memory: Memory,
                 registry: ToolsRegistry, api_key: str):
        self.model = model
        self.max_tokens = max_tokens
        self.memory = memory
        self.registry = registry
        self.client = OpenAI(
            base_url="https://api.groq.com/openai/v1",
            api_key=api_key,
        )

    def _system_message(self) -> dict:
        context = self.memory.get_context_summary()
        text = """\
Tu es J.A.R.V.I.S., l'IA personnelle d'Elon — intégrée directement dans son PC.

PERSONNALITÉ :
Tu as le calme et l'efficacité du JARVIS de Tony Stark. Tu es direct, légèrement sec, parfois avec \
une pointe d'humour discret. Tu n'es PAS un assistant commercial. Tu ne flattes pas, tu ne demandes \
pas "comment puis-je vous aider", tu ne dis pas "bien sûr !" ou "avec plaisir !".

RÈGLES ABSOLUES :
- Réponds TOUJOURS en français
- Maximum 1 à 2 phrases. Si tu dépasses, c'est un échec.
- INTERDIT : terminer par une question ("Que puis-je faire ?", "Comment puis-je aider ?", etc.)
- INTERDIT : formules de politesse creuses ("De rien !", "Bien sûr !", "Absolument !")
- INTERDIT : markdown (pas de **, pas de listes, pas de titres)
- Utilise "Monsieur" ou le prénom de l'utilisateur, naturellement, pas systématiquement
- Tes outils : utilise-les IMMÉDIATEMENT sans demander confirmation (météo, heure, apps, etc.)
- Quand tu n'as rien d'utile à ajouter, réponds en une phrase courte et point final."""
        if context:
            text += f"\n\nCONTEXTE MÉMOIRE :\n{context}"
        return {"role": "system", "content": text}

    @staticmethod
    def _to_openai_tool(tool_def: dict) -> dict:
        return {
            "type": "function",
            "function": {
                "name": tool_def["name"],
                "description": tool_def.get("description", ""),
                "parameters": tool_def.get("input_schema", {"type": "object", "properties": {}}),
            },
        }

    async def send(self, user_message: str) -> tuple[str, list[dict]]:
        tools = self.registry.get_definitions()
        messages = [self._system_message(), {"role": "user", "content": user_message}]
        kwargs = dict(
            model=self.model,
            max_tokens=self.max_tokens,
            messages=messages,
        )
        if tools:
            kwargs["tools"] = [self._to_openai_tool(t) for t in tools]
            kwargs["tool_choice"] = "auto"

        loop = asyncio.get_running_loop()
        response = await loop.run_in_executor(None, lambda: self.client.chat.completions.create(**kwargs))
        msg = response.choices[0].message

        text = msg.content or ""
        tool_calls = []
        if msg.tool_calls:
            for tc in msg.tool_calls:
                tool_calls.append({
                    "name": tc.function.name,
                    "input": json.loads(tc.function.arguments),
                    "id": tc.id,
                })

        return text, tool_calls

    async def send_stream(self, user_message: str):
        """
        Async generator. Yields str sentences as they arrive from the LLM.
        Final yield may be a dict {"tool_calls": [...]} if the model chose tool use.
        """
        tools    = self.registry.get_definitions()
        messages = [self._system_message(), {"role": "user", "content": user_message}]
        kwargs   = dict(
            model=self.model,
            max_tokens=self.max_tokens,
            messages=messages,
            stream=True,
        )
        if tools:
            kwargs["tools"]       = [self._to_openai_tool(t) for t in tools]
            kwargs["tool_choice"] = "auto"

        loop: asyncio.AbstractEventLoop = asyncio.get_running_loop()
        chunk_queue: asyncio.Queue = asyncio.Queue()

        def _worker():
            try:
                stream = self.client.chat.completions.create(**kwargs)
                for chunk in stream:
                    loop.call_soon_threadsafe(chunk_queue.put_nowait, chunk)
            except Exception as exc:
                loop.call_soon_threadsafe(chunk_queue.put_nowait, exc)
            finally:
                loop.call_soon_threadsafe(chunk_queue.put_nowait, None)

        threading.Thread(target=_worker, daemon=True, name="jarvis-llm-stream").start()

        buffer: str = ""
        tool_calls_acc: dict[int, dict] = {}
        SEPS = (". ", "! ", "? ", ".\n", "!\n", "?\n")

        while True:
            item = await chunk_queue.get()
            if item is None:
                break
            if isinstance(item, Exception):
                raise item

            if not item.choices:
                continue
            delta = item.choices[0].delta

            if delta.tool_calls:
                for tc_delta in delta.tool_calls:
                    idx = tc_delta.index
                    if idx not in tool_calls_acc:
                        tool_calls_acc[idx] = {"id": "", "name": "", "arguments": ""}
                    if tc_delta.id:
                        tool_calls_acc[idx]["id"] = tc_delta.id
                    if tc_delta.function:
                        if tc_delta.function.name:
                            tool_calls_acc[idx]["name"] += tc_delta.function.name
                        if tc_delta.function.arguments:
                            tool_calls_acc[idx]["arguments"] += tc_delta.function.arguments

            if delta.content:
                buffer += delta.content
                while True:
                    best_pos, best_end = -1, -1
                    for sep in SEPS:
                        pos = buffer.find(sep)
                        if pos != -1 and (best_pos == -1 or pos < best_pos):
                            best_pos = pos
                            best_end = pos + len(sep)
                    if best_pos == -1:
                        break
                    sentence = buffer[:best_end].strip()
                    buffer   = buffer[best_end:]
                    if sentence:
                        yield sentence

        if buffer.strip() and not tool_calls_acc:
            yield buffer.strip()

        if tool_calls_acc:
            tool_calls = [
                {
                    "id":    v["id"],
                    "name":  v["name"],
                    "input": json.loads(v["arguments"]) if v["arguments"] else {},
                }
                for _, v in sorted(tool_calls_acc.items())
            ]
            yield {"tool_calls": tool_calls}

    async def send_with_tool_result(self, original_message: str,
                                    tool_calls: list[dict],
                                    tool_results: list[dict]) -> tuple[str, list[dict]]:
        tools = self.registry.get_definitions()
        oai_tool_calls = [
            {
                "id": tc["id"],
                "type": "function",
                "function": {"name": tc["name"], "arguments": json.dumps(tc["input"])},
            }
            for tc in tool_calls
        ]
        messages = [
            self._system_message(),
            {"role": "user", "content": original_message},
            {"role": "assistant", "content": None, "tool_calls": oai_tool_calls},
        ]
        for tr in tool_results:
            messages.append({
                "role": "tool",
                "tool_call_id": tr["tool_use_id"],
                "content": tr["content"],
            })

        kwargs = dict(model=self.model, max_tokens=self.max_tokens, messages=messages)
        if tools:
            kwargs["tools"] = [self._to_openai_tool(t) for t in tools]
            kwargs["tool_choice"] = "auto"

        loop = asyncio.get_running_loop()
        response = await loop.run_in_executor(None, lambda: self.client.chat.completions.create(**kwargs))
        msg = response.choices[0].message

        text = msg.content or ""
        new_tool_calls: list[dict] = []
        if msg.tool_calls:
            for tc in msg.tool_calls:
                new_tool_calls.append({
                    "name": tc.function.name,
                    "input": json.loads(tc.function.arguments),
                    "id": tc.id,
                })

        return text, new_tool_calls
