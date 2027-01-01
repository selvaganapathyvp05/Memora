import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ChatMessage:
    role: str
    content: str


class LLMProvider(Protocol):
    def complete(self, messages: list[ChatMessage]) -> str: ...


class FakeProvider:
    """Deterministic offline provider for local development and tests."""

    def complete(self, messages: list[ChatMessage]) -> str:
        latest = next((m.content for m in reversed(messages) if m.role == "user"), "")
        system = next((m.content for m in messages if m.role == "system"), "")
        if "No strong evidence was retrieved" in system:
            return "I don’t have enough reliable information to answer that. I’ll connect you with a support agent."
        match = re.search(r"^\[([A-Za-z0-9_-]+)\] [^\n]*?: (.+)$", system, re.MULTILINE)
        if match:
            return f"{match.group(2)} [{match.group(1)}]"
        return f"Thanks for explaining that. I’ll help with: {latest[:400]}"


class OpenAICompatibleProvider:
    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 30):
        if not api_key:
            raise ValueError("MEMORA_LLM_API_KEY is required for the OpenAI-compatible provider")
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def complete(self, messages: list[ChatMessage]) -> str:
        payload = json.dumps({"model": self.model,
                              "messages": [{"role": m.role, "content": m.content} for m in messages]}).encode()
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions", data=payload, method="POST",
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                result = json.loads(response.read())
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise RuntimeError("LLM provider request failed") from exc
        try:
            return result["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("LLM provider returned an invalid response") from exc


def create_provider(settings) -> LLMProvider:
    if settings.llm_provider == "fake":
        return FakeProvider()
    if settings.llm_provider == "openai_compatible":
        return OpenAICompatibleProvider(settings.llm_base_url, settings.llm_api_key, settings.llm_model)
    raise ValueError(f"Unknown LLM provider: {settings.llm_provider}")
