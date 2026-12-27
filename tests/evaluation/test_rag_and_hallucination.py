from __future__ import annotations

import pytest

from document_processing import chunk_pages, extract_document_pages, validate_file
from evaluation_engine.schemas import MetricMeasurementType
from hallucination_detector import (
    ClaimVerdict,
    EvidencePassage,
    HallucinationDetector,
    HallucinationInput,
    compute_labeled_verification_metrics,
)
from rag_evaluation import (
    EmbeddingProvider,
    RAGEvaluationInput,
    RAGEvaluator,
    compute_retrieval_metrics,
    hybrid_retrieve,
)


@pytest.mark.asyncio
async def test_document_processing_and_hybrid_retrieval() -> None:
    md_bytes = (
        b"# AI EvalOps Guide\n\n"
        b"AI EvalOps supports PostgreSQL for authoritative state and Qdrant for vector search.\n"
        b"Ollama enables local model execution without external API keys.\n"
    )
    sha = validate_file("guide.md", md_bytes)
    assert len(sha) == 64

    pages = extract_document_pages("guide.md", md_bytes)
    assert len(pages) == 1
    chunks = chunk_pages(pages, chunk_size=12, chunk_overlap=3)
    assert len(chunks) >= 2

    emb = EmbeddingProvider(backend="deterministic")
    vectors = await emb.embed_texts([c.content for c in chunks])
    q_vec = (await emb.embed_texts(["Qdrant vector search"]))[0]

    candidates = [
        {"chunk_id": str(c.chunk_index), "content": c.content, "vector": vec}
        for c, vec in zip(chunks, vectors, strict=True)
    ]
    results = hybrid_retrieve("Qdrant vector search", q_vec, candidates, top_k=2)
    assert len(results) >= 1
    assert "Qdrant" in results[0].content

    ir = compute_retrieval_metrics(["0", "1"], {"0"})
    assert ir["precision_at_k"] == 0.5
    assert ir["recall_at_k"] == 1.0
    assert ir["mrr"] == 1.0


@pytest.mark.asyncio
async def test_rag_evaluator_reference_unavailable_honesty() -> None:
    evaluator = RAGEvaluator()
    out = await evaluator.evaluate(
        RAGEvaluationInput(
            question="What database does AI EvalOps use?",
            generated_answer="AI EvalOps uses PostgreSQL and Qdrant.",
            retrieved_contexts=["AI EvalOps uses PostgreSQL for state and Qdrant for vectors."],
            reference_answer=None,
        )
    )
    mmap = out.metric_map()
    assert mmap["faithfulness"].measurement_type == MetricMeasurementType.MEASURED
    assert mmap["faithfulness"].value is not None and mmap["faithfulness"].value > 0.5
    assert mmap["context_recall"].measurement_type == MetricMeasurementType.UNAVAILABLE
    assert mmap["answer_correctness"].measurement_type == MetricMeasurementType.UNAVAILABLE


@pytest.mark.asyncio
async def test_hallucination_detector_supported_contradicted_unsupported() -> None:
    detector = HallucinationDetector()
    out = await detector.evaluate(
        HallucinationInput(
            response_text=(
                "PostgreSQL is the authoritative database. "
                "Qdrant is not used for vector storage. "
                "Mars has three purple moons. "
                "You should always validate outputs."
            ),
            source_passages=[
                EvidencePassage(
                    passage="PostgreSQL is the authoritative database for AI EvalOps.",
                    source_document="arch.md",
                    page_number=1,
                ),
                EvidencePassage(
                    passage="Qdrant is used for vector storage and semantic retrieval.",
                    source_document="arch.md",
                    page_number=2,
                ),
            ],
        )
    )
    claims = out.artifacts["claims"]
    verdicts = [c["verdict"] for c in claims]
    assert verdicts[0] == ClaimVerdict.SUPPORTED.value
    assert verdicts[1] == ClaimVerdict.CONTRADICTED.value
    assert verdicts[2] == ClaimVerdict.UNSUPPORTED.value
    assert verdicts[3] == ClaimVerdict.NOT_VERIFIABLE.value

    labeled = compute_labeled_verification_metrics(
        ["supported", "contradicted", "unsupported"],
        ["supported", "contradicted", "unsupported"],
    )
    assert labeled["accuracy"] == 1.0
    assert labeled["f1"] == 1.0
