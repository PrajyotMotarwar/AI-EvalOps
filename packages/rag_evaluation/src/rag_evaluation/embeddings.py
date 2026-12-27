from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Iterable

import httpx


class EmbeddingProvider:
    """Unified embedding generator supporting Ollama, SentenceTransformers, and deterministic hashing."""

    def __init__(
        self,
        model_name: str = "nomic-embed-text",
        ollama_base_url: str = "http://localhost:11434",
        backend: str = "auto",
        dim: int = 128,
    ) -> None:
        self.model_name = model_name
        self.ollama_base_url = ollama_base_url.rstrip("/")
        self.backend = backend
        self.dim = dim

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        if self.backend in {"ollama", "auto"}:
            try:
                return await self._embed_ollama(texts)
            except Exception:
                if self.backend == "ollama":
                    raise

        if self.backend in {"sentence_transformers", "auto"}:
            try:
                return self._embed_sentence_transformers(texts)
            except Exception:
                if self.backend == "sentence_transformers":
                    raise

        return [self._deterministic_hash_embedding(t, dim=self.dim) for t in texts]

    async def _embed_ollama(self, texts: list[str]) -> list[list[float]]:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"{self.ollama_base_url}/api/embed",
                json={"model": self.model_name, "input": texts},
            )
            if resp.status_code == 404:
                vectors: list[list[float]] = []
                for text in texts:
                    r = await client.post(
                        f"{self.ollama_base_url}/api/embeddings",
                        json={"model": self.model_name, "prompt": text},
                    )
                    r.raise_for_status()
                    vec = r.json().get("embedding")
                    if not vec:
                        raise ValueError("Empty embedding returned by Ollama.")
                    vectors.append(vec)
                return vectors

            resp.raise_for_status()
            vectors = resp.json().get("embeddings", [])
            if not vectors or len(vectors) != len(texts):
                raise ValueError("Invalid embeddings returned by Ollama /api/embed.")
            return vectors

    def _embed_sentence_transformers(self, texts: list[str]) -> list[list[float]]:
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer(self.model_name)
        arr = model.encode(texts, normalize_embeddings=True)
        return [row.tolist() for row in arr]

    @staticmethod
    def _deterministic_hash_embedding(text: str, dim: int = 128) -> list[float]:
        """Feature-hashing embedding for deterministic offline/CI testing."""
        vec = [0.0] * dim
        tokens = re.findall(r"[a-z0-9]+", text.lower())
        for tok in tokens:
            digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "big") % dim
            sign = 1.0 if (digest[4] % 2 == 0) else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]


def cosine_similarity(a: Iterable[float], b: Iterable[float]) -> float:
    va = list(a)
    vb = list(b)
    if not va or len(va) != len(vb):
        return 0.0
    dot = sum(x * y for x, y in zip(va, vb, strict=True))
    na = math.sqrt(sum(x * x for x in va))
    nb = math.sqrt(sum(y * y for y in vb))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)
