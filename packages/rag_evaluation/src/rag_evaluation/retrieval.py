from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any

from rag_evaluation.embeddings import cosine_similarity


@dataclass
class RetrievedChunk:
    chunk_id: str
    content: str
    score: float
    document_id: str | None = None
    page_number: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def semantic_retrieve(
    query_vector: list[float],
    candidates: list[dict[str, Any]],
    top_k: int = 5,
) -> list[RetrievedChunk]:
    scored: list[RetrievedChunk] = []
    for c in candidates:
        vec = c.get("vector")
        if not vec:
            continue
        score = cosine_similarity(query_vector, vec)
        scored.append(
            RetrievedChunk(
                chunk_id=str(c["chunk_id"]),
                content=str(c["content"]),
                score=round(score, 6),
                document_id=c.get("document_id"),
                page_number=c.get("page_number"),
                metadata=c.get("metadata", {}),
            )
        )
    scored.sort(key=lambda x: x.score, reverse=True)
    return scored[:top_k]


def keyword_retrieve(
    query: str,
    candidates: list[dict[str, Any]],
    top_k: int = 5,
) -> list[RetrievedChunk]:
    q_tokens = set(_tokenize(query))
    if not q_tokens:
        return []

    scored: list[RetrievedChunk] = []
    for c in candidates:
        doc_tokens = _tokenize(str(c["content"]))
        if not doc_tokens:
            continue
        overlap = sum(1 for t in doc_tokens if t in q_tokens)
        score = overlap / (math.sqrt(len(doc_tokens)) * math.sqrt(len(q_tokens)))
        if overlap > 0:
            scored.append(
                RetrievedChunk(
                    chunk_id=str(c["chunk_id"]),
                    content=str(c["content"]),
                    score=round(score, 6),
                    document_id=c.get("document_id"),
                    page_number=c.get("page_number"),
                    metadata=c.get("metadata", {}),
                )
            )
    scored.sort(key=lambda x: x.score, reverse=True)
    return scored[:top_k]


def hybrid_retrieve(
    query: str,
    query_vector: list[float],
    candidates: list[dict[str, Any]],
    top_k: int = 5,
    alpha: float = 0.65,
) -> list[RetrievedChunk]:
    sem = {c.chunk_id: c for c in semantic_retrieve(query_vector, candidates, top_k=len(candidates))}
    kw = {c.chunk_id: c for c in keyword_retrieve(query, candidates, top_k=len(candidates))}
    all_ids = set(sem) | set(kw)
    fused: list[RetrievedChunk] = []
    for cid in all_ids:
        s_chunk = sem.get(cid)
        k_chunk = kw.get(cid)
        s_score = s_chunk.score if s_chunk else 0.0
        k_score = k_chunk.score if k_chunk else 0.0
        base = s_chunk or k_chunk
        assert base is not None
        fused.append(
            RetrievedChunk(
                chunk_id=cid,
                content=base.content,
                score=round(alpha * s_score + (1.0 - alpha) * k_score, 6),
                document_id=base.document_id,
                page_number=base.page_number,
                metadata=base.metadata,
            )
        )
    fused.sort(key=lambda x: x.score, reverse=True)
    return fused[:top_k]


def compute_retrieval_metrics(
    retrieved_ids: list[str],
    relevant_ids: set[str],
    k: int | None = None,
) -> dict[str, float]:
    """Deterministic IR metrics: Precision@k, Recall@k, MRR, and nDCG@k."""
    if not relevant_ids:
        return {}
    cutoff = k or len(retrieved_ids)
    top = retrieved_ids[:cutoff]
    if not top:
        return {"precision_at_k": 0.0, "recall_at_k": 0.0, "mrr": 0.0, "ndcg_at_k": 0.0}

    hits = [1 if rid in relevant_ids else 0 for rid in top]
    precision = sum(hits) / len(top)
    recall = sum(hits) / len(relevant_ids)

    mrr = 0.0
    for idx, hit in enumerate(hits, start=1):
        if hit:
            mrr = 1.0 / idx
            break

    dcg = sum(hit / math.log2(idx + 1) for idx, hit in enumerate(hits, start=1))
    ideal_hits = [1] * min(len(relevant_ids), len(top))
    idcg = sum(hit / math.log2(idx + 1) for idx, hit in enumerate(ideal_hits, start=1))
    ndcg = (dcg / idcg) if idcg > 0 else 0.0

    return {
        "precision_at_k": round(precision, 4),
        "recall_at_k": round(recall, 4),
        "mrr": round(mrr, 4),
        "ndcg_at_k": round(ndcg, 4),
    }
