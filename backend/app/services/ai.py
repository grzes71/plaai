"""AI calls with pricing, cache, budget and a ledger (A-01, ADR-0006).

Every call is recorded in `ai_call` with provider, model, prompt version, tokens and cost
(price from config/analysis.yaml, key "<AI_PROVIDER>/<model>"). Results are cached by
`input_hash` (provider, model, prompt version, rendered messages, temperature): an unchanged
input does not call the model again and costs nothing. Ledger rows are written in their own
transaction, so a failed run cannot lose the record of money already spent.
"""

import hashlib
import json
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.prompts import Prompt
from app.core.app_config import AppConfig, ModelPrice
from app.core.config import AIEndpoint
from app.core.logging import get_logger
from app.integrations.ai.client import AIBackend
from app.models.ai import AICall, TextEmbedding
from app.services.budget import BudgetGuard

log = get_logger("ai")
T = TypeVar("T", bound=BaseModel)


class AIConfigError(RuntimeError):
    """The model is not configured or has no price, so it cannot be used."""


class NodeError(RuntimeError):
    """The model did not return a valid answer after one retry."""


def price_for(endpoint: AIEndpoint, config: AppConfig) -> ModelPrice:
    if not endpoint.is_configured:
        raise AIConfigError(f"AI model not configured ({endpoint.price_key or 'empty'})")
    price = config.analysis.pricing.get(endpoint.price_key)
    if price is None:
        raise AIConfigError(
            f"no price for {endpoint.price_key} in config/analysis.yaml (pricing); "
            "a model without a price cannot be used"
        )
    return price


def cost_usd(price: ModelPrice, input_tokens: int, output_tokens: int) -> float:
    return (
        input_tokens * price.input_per_1m_usd + output_tokens * price.output_per_1m_usd
    ) / 1_000_000


def input_hash(endpoint: AIEndpoint, prompt_version: str, payload: Any, temperature: float) -> str:
    body = json.dumps(
        {
            "provider": endpoint.provider,
            "model": endpoint.model,
            "prompt": prompt_version,
            "temperature": temperature,
            "payload": payload,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def parse_json_object(content: str) -> Any:
    """JSON object from a model answer; tolerates a ```json fence around it."""
    text = content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text.removeprefix("json").strip()
    return json.loads(text)


@dataclass
class NodeUsage:
    calls: int = 0
    cached: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0

    def as_json(self) -> dict[str, Any]:
        return {
            "calls": self.calls,
            "cached": self.cached,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cost_usd": round(self.cost_usd, 6),
        }


@dataclass
class AIService:
    session: Session  # reads (cache lookups)
    ledger: Callable[[], Session]  # factory of sessions for ledger writes
    config: AppConfig
    backend: AIBackend
    budget: BudgetGuard
    run_id: uuid.UUID | None = None
    usage: dict[str, NodeUsage] = field(default_factory=dict)

    def _record(self, **values: Any) -> None:
        with self.ledger() as ledger:
            ledger.add(AICall(analysis_run_id=self.run_id, **values))
            ledger.commit()
        node = self.usage.setdefault(values["node_name"], NodeUsage())
        node.calls += 1
        node.cached += int(values.get("cached", False))
        node.input_tokens += values.get("input_tokens", 0)
        node.output_tokens += values.get("output_tokens", 0)
        node.cost_usd += values.get("cost_usd", 0.0)

    def cached_output(self, digest: str) -> Any | None:
        row = self.session.execute(
            select(AICall.output_json)
            .where(AICall.input_hash == digest, AICall.status == "OK", AICall.kind == "CHAT")
            .order_by(AICall.created_at.desc())
            .limit(1)
        ).first()
        return row[0] if row else None

    def chat_hash(self, endpoint: AIEndpoint, prompt: Prompt, variables: dict[str, str]) -> str:
        messages = prompt.render(variables)
        return input_hash(endpoint, prompt.version, messages, self.config.analysis.ai.temperature)

    def is_cached(self, endpoint: AIEndpoint, prompt: Prompt, variables: dict[str, str]) -> bool:
        return self.cached_output(self.chat_hash(endpoint, prompt, variables)) is not None

    def chat_json(
        self,
        node: str,
        endpoint: AIEndpoint,
        prompt: Prompt,
        variables: dict[str, str],
        schema: type[T],
    ) -> T:
        """Validated answer of the model. One retry on an invalid answer, then NodeError."""
        price = price_for(endpoint, self.config)
        options = self.config.analysis.ai
        messages = prompt.render(variables)
        digest = input_hash(endpoint, prompt.version, messages, options.temperature)
        common = {
            "kind": "CHAT",
            "node_name": node,
            "provider": endpoint.provider,
            "model": endpoint.model,
            "prompt_version": prompt.version,
            "input_hash": digest,
        }
        cached = self.cached_output(digest)
        if cached is not None:
            try:
                result = schema.model_validate(cached)
            except ValidationError:
                pass  # schema changed since: call the model again
            else:
                self._record(**common, cached=True, status="OK", output_json=cached)
                return result

        last_error = ""
        for attempt in (1, 2):
            self.budget.check()
            started = time.monotonic()
            chat = self.backend.chat(
                endpoint,
                messages,
                temperature=options.temperature,
                max_tokens=options.max_output_tokens,
            )
            cost = cost_usd(price, chat.input_tokens, chat.output_tokens)
            self.budget.charge(cost)
            spent = {
                "input_tokens": chat.input_tokens,
                "output_tokens": chat.output_tokens,
                "cost_usd": cost,
                "duration_ms": int((time.monotonic() - started) * 1000),
            }
            try:
                data = parse_json_object(chat.content)
                result = schema.model_validate(data)
            except (ValueError, ValidationError) as exc:
                last_error = f"attempt {attempt}: {exc}"[:4000]
                self._record(**common, **spent, status="INVALID", error=last_error)
                log.warning("ai.invalid_answer", node=node, attempt=attempt)
                continue
            self._record(**common, **spent, status="OK", output_json=result.model_dump(mode="json"))
            return result
        raise NodeError(f"{node}: invalid model answer after retry ({last_error})")

    def embed(
        self, node: str, endpoint: AIEndpoint, texts: dict[str, str]
    ) -> dict[str, list[float]]:
        """Embeddings by content hash; each hash is computed once per model (A-05)."""
        price = price_for(endpoint, self.config)
        model_key = endpoint.price_key
        hashes = list(texts)
        stored: dict[str, list[float]] = {}
        dims: set[int] = set()
        for i in range(0, len(hashes), 5000):
            rows = self.session.execute(
                select(
                    TextEmbedding.content_hash, TextEmbedding.embedding, TextEmbedding.dim
                ).where(
                    TextEmbedding.model_key == model_key,
                    TextEmbedding.content_hash.in_(hashes[i : i + 5000]),
                )
            ).all()
            for h, vector, dim in rows:
                stored[h] = list(vector)
                dims.add(dim)
        missing = [h for h in hashes if h not in stored]
        batch = self.config.analysis.ai.embedding_batch_size
        for i in range(0, len(missing), batch):
            chunk = missing[i : i + batch]
            self.budget.check()
            started = time.monotonic()
            result = self.backend.embed(endpoint, [texts[h] for h in chunk])
            if len(result.vectors) != len(chunk):
                raise NodeError(f"{node}: {len(result.vectors)} embeddings for {len(chunk)} texts")
            dims.update(len(v) for v in result.vectors)
            if len(dims) > 1:
                raise NodeError(
                    f"embedding dimension mismatch for {model_key}: {sorted(dims)}; "
                    "recompute embeddings after changing the model"
                )
            cost = cost_usd(price, result.input_tokens, 0)
            self.budget.charge(cost)
            with self.ledger() as ledger:  # paid for: keep even if the run fails later
                ledger.add_all(
                    TextEmbedding(model_key=model_key, content_hash=h, dim=len(v), embedding=v)
                    for h, v in zip(chunk, result.vectors, strict=True)
                )
                ledger.commit()
            stored.update(zip(chunk, result.vectors, strict=True))
            self._record(
                kind="EMBEDDING",
                node_name=node,
                provider=endpoint.provider,
                model=endpoint.model,
                prompt_version=None,
                input_hash=hashlib.sha256("|".join(chunk).encode()).hexdigest(),
                status="OK",
                input_tokens=result.input_tokens,
                cost_usd=cost,
                duration_ms=int((time.monotonic() - started) * 1000),
            )
        return stored
