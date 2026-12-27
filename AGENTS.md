# AI EvalOps — Agent & Engineering Guidelines

## Project Identity
**AI EvalOps** is a Unified LLM Evaluation and Reliability Platform combining:
1. RAG Evaluation System
2. LLM Hallucination Detector
3. LLM-as-a-Judge
4. Prompt Testing Framework

## Architectural Rules
- **Monorepo**: `apps/backend` (FastAPI), `apps/frontend` (Next.js App Router), `packages/*` (domain evaluation modules & SDK), `workers/` (Celery background tasks).
- **Adapter Isolation**: Isolate external AI/evaluation frameworks (`litellm`, `ragas`, `deepeval`, `promptfoo`, `transformers`, `mlflow`, `langfuse`) behind clean package interfaces in `packages/`.
- **Authoritative State**: PostgreSQL is the authoritative store for all application state, evaluation runs, versions, and audit logs.
- **Workspace Isolation**: Every tenant-scoped resource MUST enforce `workspace_id` filtering in PostgreSQL, Qdrant, local storage, and Celery workers.
- **Security**:
  - Never commit secrets or `.env` files.
  - Never return decrypted provider credentials from APIs.
  - Treat uploaded documents, model responses, prompts, and retrieved evidence as untrusted data (prevent prompt injection and XSS).
  - Protect webhooks against SSRF.
  - No AWS dependencies; no Streamlit.
- **Honesty & Metrics**:
  - Never fabricate evaluation results, token counts, or pricing.
  - Clearly distinguish measured, estimated, and unavailable metrics.
  - Never silently substitute an evaluated model with another model.
