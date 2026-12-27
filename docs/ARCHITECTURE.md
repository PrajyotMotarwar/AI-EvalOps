# AI EvalOps — System Architecture

AI EvalOps is a modular monorepo platform for evaluating, monitoring, and improving LLM and RAG applications.

```mermaid
flowchart TB
    subgraph Client["Frontend & External Clients"]
        UI["Next.js App Router UI"]
        SDK["Python EvalOps SDK"]
        CI["GitHub Actions CLI"]
    end

    subgraph API["FastAPI Backend (apps/backend)"]
        Auth["Auth & RBAC / API Keys"]
        REST["Versioned REST API (/api/v1)"]
        WS["WebSocket Live Monitor"]
    end

    subgraph Packages["Domain Evaluation Packages (packages/)"]
        EE["evaluation_engine"]
        MG["model_gateway (LiteLLM / Ollama)"]
        RAG["rag_evaluation (RAGAS + IR)"]
        HAL["hallucination_detector (NLI / LLM)"]
        JDG["llm_judge (DeepEval / Rubrics)"]
        PRM["prompt_testing (Promptfoo / Jinja2)"]
        DOC["document_processing"]
        EXP["experiment_tracking (MLflow)"]
    end

    subgraph Workers["Async Execution (workers/)"]
        Celery["Celery Workers & Beat Scheduler"]
    end

    subgraph Data["Data & Infrastructure"]
        PG[("PostgreSQL (Authoritative State)")]
        Redis[("Redis (Broker, Cache, PubSub)")]
        Qdrant[("Qdrant (Vector Store)")]
        FS["Local File Storage"]
    end

    UI --> REST
    UI --> WS
    SDK --> REST
    CI --> REST
    REST --> Auth
    REST --> Packages
    REST --> Celery
    Celery --> Packages
    Celery --> Redis
    WS --> Redis
    Packages --> PG
    Packages --> Qdrant
    Packages --> FS
    REST --> PG
```

## Module Boundaries
- `apps/backend`: FastAPI HTTP/WebSocket layer, SQLAlchemy models, Alembic migrations, auth, RBAC, workspace isolation.
- `apps/frontend`: Next.js App Router SPA/SSR UI with Tailwind CSS, shadcn/ui, Recharts, Monaco Editor.
- `packages/evaluation_engine`: Base interfaces, shared evaluation result schemas, quality gate evaluator.
- `packages/model_gateway`: Unified LiteLLM & Ollama gateway with token/latency/cost tracking and retries.
- `packages/document_processing`: File validation, text extraction (PDF/DOCX/TXT/MD/CSV/JSON), chunking.
- `packages/rag_evaluation`: Embedding generation, Qdrant indexing, semantic/keyword/hybrid retrieval, RAGAS + deterministic IR metrics.
- `packages/hallucination_detector`: Atomic claim extraction, evidence retrieval, NLI & LLM claim verification.
- `packages/llm_judge`: Pointwise/pairwise/multi-judge rubric evaluation, bias & calibration testing.
- `packages/prompt_testing`: Restricted Jinja2 templating, Promptfoo adapter, assertions, regression detection.
- `packages/experiment_tracking`: PostgreSQL experiment recorder + optional MLflow/Langfuse hooks.
- `packages/sdk`: Lightweight Python client for external applications.
