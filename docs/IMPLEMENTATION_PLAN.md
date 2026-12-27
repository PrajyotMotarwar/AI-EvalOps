# AI EvalOps — Implementation Plan

## Phase 1: Project Architecture & Foundation
- Monorepo structure (`apps/`, `packages/`, `workers/`, `tests/`, `docs/`, `monitoring/`, `infrastructure/`)
- Python 3.11 environment (`uv`), `pyproject.toml` with optional dependency groups
- Shared configuration (`pydantic-settings`), structured logging, centralized exception hierarchy
- PostgreSQL (SQLAlchemy async + sync), Redis, and Qdrant connection layers
- Shared evaluation interfaces and result schemas (`packages/evaluation_engine`)
- Health & readiness endpoints (`/health`, `/ready`)
- Docker Compose foundation & `Makefile`

## Phase 2: Frontend, Backend & Database
- Normalized PostgreSQL schema (30+ tables) with Alembic migrations
- Argon2 password hashing, JWT access/refresh rotation, token revocation, RBAC, workspace isolation
- Fernet encrypted provider credentials, scoped API keys, rate limiting, strict CORS
- Versioned FastAPI REST APIs (`/api/v1/*`)
- Next.js App Router + TypeScript + Tailwind + shadcn/ui + Recharts + Monaco Editor

## Phase 3: Multi-Model Gateway & Dataset Management
- Unified `model_gateway` with LiteLLM + Ollama + cloud provider adapters
- Token/latency/cost tracking, retries with exponential backoff, concurrency control
- Dataset upload (CSV/JSON/JSONL), HF import, validation, immutable versioning, filtering, export

## Phase 4: RAG Evaluation System
- `document_processing` (PyMuPDF, python-docx, TXT, MD, CSV, JSON, optional OCR)
- Chunking, Sentence Transformers / Ollama embeddings, Qdrant workspace-isolated storage
- Semantic, keyword (BM25/TF-IDF), and hybrid retrieval + optional reranking
- `rag_evaluation`: RAGAS adapter + deterministic Precision@k, Recall@k, MRR, nDCG
- RAG Evaluation Studio UI with interactive pipeline visualization

## Phase 5: LLM Hallucination Detector
- `hallucination_detector`: Atomic claim extraction & classification
- Evidence retrieval from Qdrant / reference passages
- NLI + LLM verification (Supported, Contradicted, Unsupported, Uncertain, Not verifiable)
- Groundedness, coverage, claim rates, and labeled accuracy/F1 metrics
- Hallucination Detector UI with color-coded claims & human review

## Phase 6: LLM-as-a-Judge
- `llm_judge`: DeepEval + LiteLLM adapter
- Pointwise, pairwise, reference-based, reference-free, multi-judge, human evaluation
- Configurable rubrics, prompt-injection-resistant judge prompts, bounded retries
- Bias & calibration: order reversal, blind IDs, position/self-preference bias, Cohen's kappa / Pearson r
- Judge Studio UI

## Phase 7: Prompt Testing Framework
- `prompt_testing`: Restricted Jinja2 sandbox, immutable prompt versions, diffing, rollback
- Promptfoo adapter + deterministic assertion engine (exact, regex, keywords, JSON schema, semantic similarity, length, rubric, latency, cost)
- Regression detection against baseline + GitHub Actions CI/CD CLI

## Phase 8: Advanced EvalOps
- Unified evaluation pipelines (Celery + Redis + PostgreSQL state + WebSocket live monitor)
- Human-in-the-loop review queue
- Experiment tracking (PostgreSQL + optional MLflow)
- Quality gates (pass / fail / insufficient_data)
- Analytics & Leaderboards
- Optional Langfuse, OpenTelemetry, Prometheus, Grafana
- Python SDK (`packages/sdk`), scheduled evaluations, SSRF-safe webhooks, PDF/Excel/CSV/JSON reports

## Phase 9: Security, Testing, Docker, CI/CD & Delivery
- Security hardening & audit logging
- Pytest unit, integration, and AI evaluation tests
- Vitest + React Testing Library frontend tests
- Playwright / browser E2E validation
- Docker builds & compose verification
- Complete documentation & Mermaid diagrams
