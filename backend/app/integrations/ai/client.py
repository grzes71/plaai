"""Backends for an API compatible with OpenAI Chat Completions and Embeddings (ADR-0006).

The backend only talks to the provider. Pricing, caching, the budget and the call ledger are
in app.services.ai, so tests replace the backend with a fake and never call a real API.
"""

from dataclasses import dataclass
from typing import Any, Protocol

from openai import OpenAI

from app.core.config import AIEndpoint


@dataclass(frozen=True)
class ChatResult:
    content: str
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class EmbeddingResult:
    vectors: list[list[float]]
    input_tokens: int


class AIBackend(Protocol):
    def chat(
        self,
        endpoint: AIEndpoint,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        max_tokens: int,
    ) -> ChatResult: ...

    def embed(self, endpoint: AIEndpoint, texts: list[str]) -> EmbeddingResult: ...


class OpenAICompatibleBackend:
    """openai SDK with `base_url` from .env; JSON mode (`response_format=json_object`)."""

    def __init__(self, timeout_seconds: float = 120, max_retries: int = 2) -> None:
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self._clients: dict[tuple[str, str], OpenAI] = {}

    def _client(self, endpoint: AIEndpoint) -> OpenAI:
        key = (endpoint.base_url, endpoint.api_key)
        if key not in self._clients:
            self._clients[key] = OpenAI(
                api_key=endpoint.api_key,
                base_url=endpoint.base_url or None,
                timeout=self.timeout_seconds,
                max_retries=self.max_retries,
            )
        return self._clients[key]

    def chat(
        self,
        endpoint: AIEndpoint,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        max_tokens: int,
    ) -> ChatResult:
        response = self._client(endpoint).chat.completions.create(  # type: ignore[call-overload]
            model=endpoint.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format={"type": "json_object"},
        )
        usage: Any = response.usage
        return ChatResult(
            content=response.choices[0].message.content or "",
            input_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
            output_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
        )

    def embed(self, endpoint: AIEndpoint, texts: list[str]) -> EmbeddingResult:
        response = self._client(endpoint).embeddings.create(model=endpoint.model, input=texts)
        ordered = sorted(response.data, key=lambda d: d.index)
        usage: Any = response.usage
        return EmbeddingResult(
            vectors=[list(d.embedding) for d in ordered],
            input_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
        )
