from __future__ import annotations

from typing import Any

from upstash_vector import Index

from app.core.config import get_settings

_vector_index: Index | None = None


def get_vector_index() -> Index | None:
    global _vector_index
    settings = get_settings()
    if not settings.UPSTASH_VECTOR_REST_URL or not settings.UPSTASH_VECTOR_REST_TOKEN:
        return None
    if _vector_index is None:
        _vector_index = Index(
            url=settings.UPSTASH_VECTOR_REST_URL,
            token=settings.UPSTASH_VECTOR_REST_TOKEN,
        )
    return _vector_index


def workspace_namespace(workspace_id: str, kb_id: str) -> str:
    return f"ws_{workspace_id}_kb_{kb_id}".replace("-", "_")


def get_index_dimension() -> int | None:
    idx = get_vector_index()
    if idx is None:
        return None
    info = idx.info()
    return getattr(info, "dimension", None)


def upsert_vectors(
    namespace: str,
    vectors: list[tuple[str, list[float], dict[str, Any]]],
    batch_size: int = 100,
) -> bool:
    idx = get_vector_index()
    if idx is None or not vectors:
        return False
    for i in range(0, len(vectors), batch_size):
        batch = vectors[i : i + batch_size]
        idx.upsert(vectors=batch, namespace=namespace)
    return True


def query_vectors(
    namespace: str,
    vector: list[float],
    top_k: int = 5,
    filter_expr: str | None = None,
) -> list[Any]:
    idx = get_vector_index()
    if idx is None:
        return []
    return idx.query(
        vector=vector,
        top_k=top_k,
        include_metadata=True,
        include_data=False,
        namespace=namespace,
        filter=filter_expr or "",
    )


def delete_vectors(namespace: str, ids: list[str]) -> bool:
    idx = get_vector_index()
    if idx is None or not ids:
        return False
    idx.delete(ids=ids, namespace=namespace)
    return True


def check_vector_health() -> dict[str, Any]:
    idx = get_vector_index()
    if idx is None:
        return {"status": "unconfigured"}
    try:
        info = idx.info()
        return {
            "status": "ok",
            "dimension": getattr(info, "dimension", None),
            "vector_count": getattr(info, "vector_count", None),
            "similarity_function": str(getattr(info, "similarity_function", "")),
        }
    except Exception as exc:  # noqa: BLE001
        return {"status": "unavailable", "error": str(exc)}
