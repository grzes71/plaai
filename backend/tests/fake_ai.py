"""Fake AI backend for tests: never calls a real provider (docs/QUALITY.md)."""

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.core.config import AIEndpoint
from app.integrations.ai.client import ChatResult, EmbeddingResult

EVIDENCE_RE = re.compile(r"(?:SOURCE|COMPARED): \[(?P<lid>[^\]]+)\] \([^)]*\) (?P<text>[^\n]+)")
ID_RE = re.compile(r"Przepis źródłowy \((?P<lid>[^)]+)\):\n(?P<text>[^\n]+)")
DEF_RE = re.compile(r"Definicja (?P<k>[AB]) \((?P<lid>[^,]+),")

Handler = Callable[[str, str], Any]


def kind_of(system: str) -> str:
    if "czy odesłanie w przepisie" in system:
        return "assess_reference"
    if "Porównujesz dwie definicje" in system:
        return "analyze_definition"
    if "krytycznym recenzentem" in system:
        return "legal_review"
    if "Oceniasz priorytet" in system:
        return "priority_scoring"
    raise AssertionError("unknown prompt")


def assess_reference(system: str, user: str) -> Any:
    return {
        "verdict": "BROKEN",
        "title": "Odesłanie do nieistniejącej jednostki",
        "summary": "Przepis odsyła do jednostki, której nie ma w analizowanym tekście.",
        "reasoning": "Jednostka docelowa nie występuje w tekście aktu docelowego.",
        "counter_arguments": ["Tekst może nie uwzględniać późniejszej nowelizacji."],
        "potential_consequence": "Trudność w ustaleniu, który przepis stosować.",
        "explained_by": [],
        "self_assessed_confidence": "MEDIUM",
    }


def analyze_definition(system: str, user: str) -> Any:
    ids = {m["k"]: m["lid"] for m in DEF_RE.finditer(user)}
    return {
        "inconsistent": True,
        "title": "Różne definicje tego samego pojęcia",
        "summary": "Dwie ustawy definiują to samo pojęcie w odmienny sposób.",
        "reasoning": "Zakresy definicji różnią się, a ustawy mogą być stosowane razem.",
        "differences": ["Inny zakres pojęcia"],
        "scope_comparison": {"overlap": "PARTIALLY_OVERLAPPING", "explanation": "Częściowo."},
        "counter_arguments": ["Ustawodawca mógł celowo przyjąć różne definicje."],
        "potential_consequence": "Rozbieżne decyzje.",
        "quotes": [],
        "self_assessed_confidence": "LOW",
        "_ids": ids,
    }


def legal_review(system: str, user: str) -> Any:
    m = EVIDENCE_RE.search(user)
    assert m, "evidence block expected in the review prompt"
    return {
        "outcome": "LIKELY",
        "reasoning": "Nie znaleziono przepisu przejściowego wyjaśniającego odesłanie.",
        "supporting_arguments": ["Jednostka docelowa nie istnieje."],
        "opposing_arguments": ["Tekst może być nieaktualny."],
        "cited_evidence": [
            {
                "logical_provision_id": m["lid"],
                "quoted_text": m["text"][:40].rstrip("…"),
                "role": "SOURCE",
                "explanation": "Przepis z odesłaniem.",
            }
        ],
        "exceptions_checked": "Przepisy przejściowe z wyników wyszukiwania.",
        "further_verification": "Sprawdzić aktualny tekst jednolity.",
        "proposed_solution": "Poprawić odesłanie.",
    }


def priority_scoring(system: str, user: str) -> Any:
    keys = ("legal_impact", "scope", "rights", "ambiguity", "likelihood", "urgency")
    return {k: {"score": 6, "rationale": f"Uzasadnienie oceny {k}."} for k in keys}


DEFAULTS: dict[str, Handler] = {
    "assess_reference": assess_reference,
    "analyze_definition": analyze_definition,
    "legal_review": legal_review,
    "priority_scoring": priority_scoring,
}


def vector(text: str, dim: int = 16) -> list[float]:
    """Deterministic bag-of-words vector: equal texts give equal vectors."""
    out = [0.0] * dim
    for word in text.lower().split():
        h = int(hashlib.sha256(word.encode()).hexdigest(), 16)
        out[h % dim] += 1.0
    return out if any(out) else [1.0] + [0.0] * (dim - 1)


@dataclass
class FakeBackend:
    handlers: dict[str, Handler] = field(default_factory=lambda: dict(DEFAULTS))
    chats: list[tuple[str, str]] = field(default_factory=list)  # (kind, user message)
    embedded: int = 0

    def chat(
        self,
        endpoint: AIEndpoint,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        max_tokens: int,
    ) -> ChatResult:
        system, user = messages[0]["content"], messages[1]["content"]
        kind = kind_of(system)
        self.chats.append((kind, user))
        answer = self.handlers[kind](system, user)
        content = answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False)
        return ChatResult(content, (len(system) + len(user)) // 3, len(content) // 3)

    def embed(self, endpoint: AIEndpoint, texts: list[str]) -> EmbeddingResult:
        self.embedded += len(texts)
        return EmbeddingResult([vector(t) for t in texts], sum(len(t) for t in texts) // 3)

    def count(self, kind: str) -> int:
        return sum(1 for k, _ in self.chats if k == kind)
