"""Extraction of legal definitions (A-04, docs/AGENT_DESIGN.md "Definition Analyzer").

Two forms are recognised in the original text of provisions:

- statutory glossaries: a unit "Ilekroć w ustawie jest mowa o:" / "Użyte w ustawie określenia
  oznaczają:" followed by points "1) obiekcie budowlanym - należy przez to rozumieć ...";
- inline definitions: "Ilekroć w ustawie jest mowa o gminie, należy przez to rozumieć ...",
  "przez użyte w niniejszej ustawie pojęcie „X” rozumie się ...".

The scope of a definition comes from the words after "Ilekroć w" (ustawa, rozdział, dział,
przepisy odrębne). `term_lemma` is the term with every word lemmatised by simplemma
(ADR-0008); the glossary form is in the locative case ("o obiekcie budowlanym"), the lemma
("obiekt budowlany") lets definitions from different acts be grouped.
"""

import hashlib
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from functools import lru_cache

import simplemma

from app.services.parser import collapse, normalize

GLOSSARY_RE = re.compile(
    r"(?:Ilekroć\s+w\s+(?P<s1>[^:]{3,200}?)\s+jest\s+mowa\s+o\s*:"
    r"|Użyte\s+w\s+(?P<s2>[^:]{3,200}?)\s+określeni[ae]\s+oznacza(?:ją)?\s*:"
    r"|(?P<s3>W\s+[^:]{3,200}?)\s+użyte\s+określeni[ae]\s+oznacza(?:ją)?\s*:)",
    re.IGNORECASE,
)
POINT_RE = re.compile(r"^\s*\S+\)\s*(?P<term>.+?)\s+[-–—]\s+(?P<body>.+)$", re.DOTALL)
INLINE_RE = re.compile(
    r"Ilekroć\s+w\s+(?P<scope>[^,;:]{3,200}?)\s+jest\s+mowa\s+o\s+(?P<term>[^;:]{2,300}?)"
    r"\s*(?:,|[-–—])\s*(?:należy\s+przez\s+to\s+rozumieć|rozumie\s+się\s+przez\s+to)\s+"
    r"(?P<body>.+)",
    re.IGNORECASE | re.DOTALL,
)
CONCEPT_RE = re.compile(
    r"przez\s+użyte\s+w\s+(?P<scope>[^„]{3,120}?)\s+pojęci[ea]\s+„(?P<term>[^”]+)”\s+"
    r"rozumie\s+się\s+(?P<body>.+)",
    re.IGNORECASE | re.DOTALL,
)
BODY_PREFIX_RE = re.compile(
    r"^(?:należy\s+przez\s+to\s+rozumieć|rozumie\s+się\s+przez\s+to)\s+", re.IGNORECASE
)
OTHER_ACT_RE = re.compile(r"(w\s+rozumieniu|o\s+który[mc]h?\s+mowa\s+w)\b.*\b(ustaw|kodeks)", re.I)
WORD_RE = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*", re.UNICODE)
QUOTES = "„”\"'«»"

SYSTEMATISING = {"BOOK", "PART", "TITLE", "DIVISION", "CHAPTER", "SUBCHAPTER"}


@dataclass
class ProvisionNode:
    """Minimal provision view used by extraction (ORM rows or parser units)."""

    key: str  # id used to point at the provision (uuid as text or index)
    logical_provision_id: str
    provision_type: str
    original_text: str
    is_repealed: bool
    parent: str | None
    children: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ExtractedDefinition:
    provision_key: str
    logical_provision_id: str
    defined_term: str
    term_lemma: str
    definition_text: str
    normalized_definition: str
    definition_kind: str  # GLOSSARY | INLINE
    scope_type: str
    scope_description: str
    scope_provision_ids: tuple[str, ...]
    refers_to_other_act: bool

    @property
    def content_hash(self) -> str:
        body = f"{self.term_lemma}|{self.normalized_definition}|{self.scope_type}"
        return hashlib.sha256(body.encode("utf-8")).hexdigest()


@lru_cache(maxsize=20000)
def _lemma_word(word: str) -> str:
    return str(simplemma.lemmatize(word, lang="pl"))


def lemmatize_term(term: str) -> str:
    words = WORD_RE.findall(term.lower())
    return " ".join(_lemma_word(w) for w in words)[:255]


def similar_lemmas(a: str, b: str, min_ratio: float = 0.6) -> bool:
    """Multi-word terms whose words pairwise look alike (lemmatiser errors, e.g. 'remonta').

    Single words are not compared this way: 'budowa' and 'budowla' differ in meaning. At
    least one word must be identical.
    """
    wa, wb = a.split(), b.split()
    if a == b or len(wa) < 2 or len(wa) != len(wb):
        return a == b
    return all(
        SequenceMatcher(None, x, y).ratio() >= min_ratio for x, y in zip(wa, wb, strict=True)
    )


def clean_term(term: str) -> str:
    return collapse(term).strip(QUOTES + " ,")


def normalize_definition(body: str) -> str:
    text = BODY_PREFIX_RE.sub("", collapse(body))
    return normalize(text).rstrip(" ;.,")


def scope_of(scope_text: str) -> str:
    s = scope_text.lower()
    if "odrębnych" in s or "innych ustaw" in s:
        return "ACT_AND_OTHER_ACTS" if re.search(r"ustawy\s+(albo|lub|i)", s) else "OTHER_ACTS"
    if "rozdzia" in s:
        return "CHAPTER"
    if "oddzia" in s:
        return "SUBCHAPTER"
    if re.search(r"\bdzia", s):
        return "DIVISION"
    if re.search(r"\bart\.|artykuł|przepisach\s+art", s):
        return "PROVISIONS"
    if "ustaw" in s or "kodeks" in s:
        return "ACT"
    return "UNKNOWN"


class Extractor:
    def __init__(self, nodes: list[ProvisionNode]) -> None:
        self.nodes = {n.key: n for n in nodes}
        self.order = [n.key for n in nodes]
        for n in nodes:
            if n.parent and n.parent in self.nodes:
                self.nodes[n.parent].children.append(n.key)

    def subtree_text(self, key: str) -> str:
        node = self.nodes[key]
        parts = [node.original_text]
        for child in node.children:
            parts.append(self.subtree_text(child))
        return collapse(" ".join(parts))

    def _scope_units(self, key: str, scope_type: str) -> tuple[str, ...]:
        wanted = {"CHAPTER": "CHAPTER", "DIVISION": "DIVISION", "SUBCHAPTER": "SUBCHAPTER"}.get(
            scope_type
        )
        if wanted is None:
            return ()
        node = self.nodes.get(key)
        while node is not None and node.provision_type != wanted:
            node = self.nodes.get(node.parent) if node.parent else None
        if node is None:
            return ()
        out: list[str] = []

        def articles(k: str) -> None:
            n = self.nodes[k]
            if n.provision_type == "ARTICLE":
                out.append(n.logical_provision_id)
            elif n.provision_type in SYSTEMATISING:
                for c in n.children:
                    articles(c)

        articles(node.key)
        return tuple(out)

    def _make(
        self, key: str, term: str, body: str, kind: str, scope_text: str
    ) -> ExtractedDefinition | None:
        term = clean_term(term)
        lemma = lemmatize_term(term)
        if not lemma or len(term) > 250:
            return None
        node = self.nodes[key]
        scope_type = scope_of(scope_text)
        definition_text = collapse(body)
        return ExtractedDefinition(
            provision_key=key,
            logical_provision_id=node.logical_provision_id,
            defined_term=term,
            term_lemma=lemma,
            definition_text=definition_text,
            normalized_definition=normalize_definition(definition_text),
            definition_kind=kind,
            scope_type=scope_type,
            scope_description=collapse(scope_text),
            scope_provision_ids=self._scope_units(key, scope_type),
            refers_to_other_act=bool(OTHER_ACT_RE.search(definition_text)),
        )

    def extract(self) -> list[ExtractedDefinition]:
        out: list[ExtractedDefinition] = []
        for key in self.order:
            node = self.nodes[key]
            if node.is_repealed or node.provision_type in SYSTEMATISING | {"ACT", "ANNEX"}:
                continue
            text = node.original_text
            glossary = GLOSSARY_RE.search(text)
            if glossary and node.children:
                scope_text = glossary.group("s1") or glossary.group("s2") or glossary.group("s3")
                for child_key in node.children:
                    child = self.nodes[child_key]
                    if child.is_repealed or child.provision_type not in {"POINT", "LETTER"}:
                        continue
                    match = POINT_RE.match(child.original_text)
                    if not match:
                        continue
                    body = self.subtree_text(child_key)
                    body = body[body.find(match.group("body")[:20]) :] if body else body
                    item = self._make(
                        child_key, match.group("term"), body, "GLOSSARY", scope_text or ""
                    )
                    if item:
                        out.append(item)
                continue
            for regex in (INLINE_RE, CONCEPT_RE):
                match = regex.search(text)
                if match:
                    body = match.group("body")
                    if node.children:
                        body = body + " " + " ".join(self.subtree_text(c) for c in node.children)
                    item = self._make(key, match.group("term"), body, "INLINE", match["scope"])
                    if item:
                        out.append(item)
                    break
        return out


def extract_definitions(nodes: list[ProvisionNode]) -> list[ExtractedDefinition]:
    return Extractor(nodes).extract()
