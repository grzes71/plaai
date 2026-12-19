"""Embeddings of provisions and terms, and hybrid search (A-05).

Hybrid search joins PostgreSQL full-text search ('simple' configuration: PostgreSQL ships no
Polish dictionary) with pgvector cosine distance, using reciprocal rank fusion. Without an
embeddings model it falls back to full-text search only.
"""

import hashlib
import re
import uuid
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models.legal import LegalProvision

log = get_logger("search")
RRF_K = 60
HNSW_MAX_DIM = 2000
WORD_RE = re.compile(r"[^\W_]{4,}", re.UNICODE)
EMBEDDED_TYPES_EXCLUDED = {"ACT", "BOOK", "PART", "TITLE", "DIVISION", "CHAPTER", "SUBCHAPTER"}


def term_hash(term_lemma: str) -> str:
    return hashlib.sha256(f"term:{term_lemma}".encode()).hexdigest()


def query_hash(query: str) -> str:
    return hashlib.sha256(f"query:{query}".encode()).hexdigest()


def embeddable(p: LegalProvision) -> bool:
    return not p.is_repealed and p.provision_type not in EMBEDDED_TYPES_EXCLUDED


def ensure_vector_index(session: Session, dim: int) -> None:
    """Partial HNSW index for one embedding dimension (the column itself has none)."""
    if dim > HNSW_MAX_DIM:
        log.info("search.no_index", dim=dim, reason="dimension above HNSW limit, exact search")
        return
    session.execute(
        text(
            f"CREATE INDEX IF NOT EXISTS ix_text_embedding_hnsw_{dim} ON text_embedding "  # noqa: S608
            f"USING hnsw ((embedding::vector({dim})) vector_cosine_ops) WHERE dim = {dim}"
        )
    )


def fts_query(query: str, max_words: int = 24) -> str | None:
    words = list(dict.fromkeys(w.lower() for w in WORD_RE.findall(query)))[:max_words]
    return " | ".join(words) if words else None


@dataclass(frozen=True)
class SearchHit:
    provision_id: uuid.UUID
    score: float


def hybrid_search(
    session: Session,
    query: str,
    version_ids: list[uuid.UUID],
    *,
    limit: int,
    query_vector: list[float] | None = None,
    model_key: str | None = None,
    exclude: set[uuid.UUID] | None = None,
) -> list[SearchHit]:
    if limit <= 0 or not version_ids:
        return []
    exclude = exclude or set()
    pool = limit * 4 + len(exclude)
    ranks: dict[uuid.UUID, float] = {}
    tsq = fts_query(query)
    if tsq:
        rows = session.execute(
            text(
                "SELECT id FROM legal_provision "
                "WHERE legal_act_version_id = ANY(:versions) AND NOT is_repealed "
                "AND to_tsvector('simple', normalized_text) @@ to_tsquery('simple', :q) "
                "ORDER BY ts_rank(to_tsvector('simple', normalized_text), "
                "to_tsquery('simple', :q)) DESC LIMIT :n"
            ),
            {"versions": version_ids, "q": tsq, "n": pool},
        ).all()
        for rank, (pid,) in enumerate(rows, start=1):
            ranks[pid] = ranks.get(pid, 0.0) + 1 / (RRF_K + rank)
    if query_vector is not None and model_key:
        dim = len(query_vector)
        literal = "[" + ",".join(f"{x:.7f}" for x in query_vector) + "]"
        rows = session.execute(
            text(
                f"SELECT p.id FROM legal_provision p JOIN text_embedding e "  # noqa: S608
                f"ON e.content_hash = p.content_hash AND e.model_key = :mk AND e.dim = {dim} "
                "WHERE p.legal_act_version_id = ANY(:versions) AND NOT p.is_repealed "
                f"ORDER BY e.embedding::vector({dim}) <=> CAST(:v AS vector({dim})) LIMIT :n"
            ),
            {"versions": version_ids, "mk": model_key, "v": literal, "n": pool},
        ).all()
        for rank, (pid,) in enumerate(rows, start=1):
            ranks[pid] = ranks.get(pid, 0.0) + 1 / (RRF_K + rank)
    hits = [SearchHit(pid, score) for pid, score in ranks.items() if pid not in exclude]
    hits.sort(key=lambda h: -h.score)
    return hits[:limit]


def similar_term_pairs(
    session: Session, hashes: list[str], model_key: str, threshold: float
) -> list[tuple[str, str, float]]:
    """Pairs of term embeddings with cosine similarity >= threshold."""
    if len(hashes) < 2:
        return []
    rows = session.execute(
        text(
            "SELECT a.content_hash, b.content_hash, 1 - (a.embedding <=> b.embedding) AS sim "
            "FROM text_embedding a JOIN text_embedding b "
            "ON a.content_hash < b.content_hash AND a.dim = b.dim "
            "WHERE a.model_key = :mk AND b.model_key = :mk "
            "AND a.content_hash = ANY(:h) AND b.content_hash = ANY(:h) "
            "AND 1 - (a.embedding <=> b.embedding) >= :t"
        ),
        {"mk": model_key, "h": hashes, "t": threshold},
    ).all()
    return [(a, b, float(s)) for a, b, s in rows]
