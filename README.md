# AI EvalOps — Unified LLM Evaluation and Reliability Platform

**AI EvalOps** is a full-stack AI Engineering, Generative AI, RAG, and LLMOps platform that combines four interconnected evaluation modules in one workspace-isolated system:

1. **RAG Evaluation System** (`packages/rag_evaluation`, `packages/document_processing`)
2. **LLM Hallucination Detector** (`packages/hallucination_detector`)
3. **LLM-as-a-Judge** (`packages/llm_judge`)
4. **Prompt Testing Framework** (`packages/prompt_testing`)

## Features
- **Multi-Model Gateway** (`packages/model_gateway`): LiteLLM + native local **Ollama** discovery & execution, request timeouts, retries with exponential backoff, and honest `measured` / `estimated` / `unavailable` telemetry.
- **Dataset & Knowledge Base Management**: CSV/JSON/JSONL upload with SHA-256 immutable versioning; PDF/DOCX/TXT/MD/CSV/JSON ingestion, chunking, embeddings, and Qdrant vector storage.
- **Unified Pipelines & Quality Gates**: Celery + Redis background execution, WebSocket live monitor, Human-in-the-loop review queue, and strict quality gates (`pass` / `fail` / `insufficient_data`).
- **Reports & Python SDK**: PDF (ReportLab), Excel (OpenPyXL), CSV, and JSON report exports, plus `packages/sdk` (`EvalOpsClient`).
- **Security**: Argon2 password hashing, JWT refresh token rotation, Fernet-encrypted provider credentials, scoped API keys, SSRF webhook validation, sandboxed Jinja2 templates, and audit logging.

## Quick Start (Local Development)

### 1. Backend & Worker (Python 3.11)
```bash
uv venv --python 3.11 .venv
.venv/Scripts/activate          # Windows
uv pip install -e ".[dev]"
cp .env.example .env
uvicorn app.main:app --app-dir apps/backend --reload --port 8000
```

### 2. Frontend (Next.js 15 + TypeScript)
```bash
cd apps/frontend
pnpm install
pnpm dev
```
Open http://localhost:3000 and register your first workspace account.

### 3. Docker Compose (Full Stack)
```bash
docker compose up --build
```

### 4. Local Ollama Setup
```bash
ollama pull llama3.1:8b
ollama pull nomic-embed-text
python scripts/check_ollama.py
```

## Testing & CI
```bash
# Backend unit, integration & evaluation tests
.venv/Scripts/pytest tests/unit tests/integration tests/evaluation -v

# Backend lint
.venv/Scripts/ruff check apps/backend packages workers tests

# Frontend typecheck, unit tests & build
cd apps/frontend && pnpm typecheck && pnpm test && pnpm build

# CI/CD Prompt Regression Gate
python scripts/ci_eval.py --suite datasets/fixtures/ci_prompt_suite.json --min-pass-rate 0.8
```

## Documentation
- [Architecture](docs/ARCHITECTURE.md)
- [Database Schema](docs/DATABASE_SCHEMA.md)
- [Evaluation & Security Workflows](docs/EVALUATION_WORKFLOWS.md)
- [Deployment & Operations](docs/DEPLOYMENT.md)
- [Implementation Plan](docs/IMPLEMENTATION_PLAN.md)
- [Implementation Status](docs/IMPLEMENTATION_STATUS.md)

## Known Limitations
- Heavyweight ML libraries (`ragas`, `deepeval`, `torch`, `transformers`, `sentence-transformers`) are isolated in `[project.optional-dependencies]` (`eval`, `ml`) so the core platform runs fast without GPU/large downloads; deterministic & lexical evaluators run out-of-the-box, and Ollama/LiteLLM provide live LLM inference.
- Live browser E2E against a running PostgreSQL + Redis + Qdrant Docker stack requires starting the compose services first (`docker compose up --build`).
