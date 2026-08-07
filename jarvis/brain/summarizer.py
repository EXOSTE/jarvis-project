class Summarizer:
    SYSTEM = (
        "Résume cette conversation en 3 à 5 phrases. "
        "Conserve les informations importantes sur l'utilisateur, ses préférences et ses demandes récurrentes. "
        "Réponds directement, sans introduction."
    )

    def __init__(self, client, model: str, max_tokens: int = 200):
        self.client     = client
        self.model      = model
        self.max_tokens = max_tokens

    def summarize(self, messages: list[tuple[int, str, str]]) -> str:
        conv = "\n".join(f"{role}: {content}" for _, role, content in messages)
        resp = self.client.chat.completions.create(
            model=self.model,
            max_tokens=self.max_tokens,
            messages=[
                {"role": "system", "content": self.SYSTEM},
                {"role": "user",   "content": conv},
            ],
        )
        return resp.choices[0].message.content or ""
