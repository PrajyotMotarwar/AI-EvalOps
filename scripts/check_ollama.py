from __future__ import annotations

import asyncio

from model_gateway import GatewayRequest, ModelProvider, UnifiedModelGateway
from rag_evaluation import EmbeddingProvider


async def main() -> None:
    gw = UnifiedModelGateway()
    print("1. Discovering Ollama models...", flush=True)
    tags = await gw.discover_ollama_models()
    print("Ollama models:", [m["name"] for m in tags], flush=True)

    print("2. Testing nomic-embed-text embeddings...", flush=True)
    emb = EmbeddingProvider(model_name="nomic-embed-text", backend="ollama")
    vecs = await emb.embed_texts(["AI EvalOps"])
    print("Ollama embed dim:", len(vecs[0]), flush=True)

    print("3. Testing llama3.1:8b chat completion...", flush=True)
    res = await gw.generate(
        GatewayRequest(
            provider=ModelProvider.OLLAMA,
            model_identifier="llama3.1:8b",
            messages=[{"role": "user", "content": "Reply with only: OLLAMA_OK"}],
            max_tokens=16,
            timeout_seconds=120.0,
        )
    )
    print("Ollama gen:", res.content.strip(), "latency_ms:", res.latency_ms, "tokens:", res.total_tokens, "cost:", res.cost_usd, flush=True)


if __name__ == "__main__":
    asyncio.run(main())
