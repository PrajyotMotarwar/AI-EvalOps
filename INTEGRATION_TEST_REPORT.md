# AI EvalOps — Integration Test Report

## Cloud & Infrastructure Verification
- **Upstash Vector**: Connected (`dimension=384`, `similarity=COSINE`). Verified via `/ready` endpoint and `upstash-vector` SDK.
- **Upstash Redis (TLS `rediss://` + REST)**: Connected. `PING` returned `True` over TLS; `SET`/`GET`/`DELETE` verified over REST.
- **Langfuse (`https://cloud.langfuse.com`)**: `auth_check()` returned `True`; test OpenTelemetry trace sent (`HTTP 200` / `207 Multi-Status`).
- **Hugging Face Hub**: `HfApi.whoami()` authenticated successfully.
- **AI Provider Discovery**:
  - Google Gemini: 50 models discovered.
  - Groq: 11 models discovered.
  - OpenRouter: 439 models discovered (including `:free` models).
  - Mistral AI: 51 models discovered.
  - Ollama: 5 local models discovered at `http://localhost:11434` (live inference timed out after 20s on host hardware).
- **Supabase PostgreSQL**: `SUPABASE_PUBLISHABLE_KEY` and `SUPABASE_SECRET_KEY` configured; **`SUPABASE_URL` and `DATABASE_URL` (PostgreSQL connection string) were not supplied**, so local SQLite (`evalops_dev.db`) is active until provided.

## Automated Test Results
- **Ruff Lint**: Passed (`0` errors).
- **Backend Pytest** (`tests/unit`, `tests/integration`, `tests/evaluation`): **13 passed**, 0 failed.
- **Frontend TypeScript (`tsc --noEmit`)**: Passed.
- **Frontend Unit Tests (`vitest run`)**: **1 passed**.
- **Frontend Production Build (`next build`)**: Passed (17 static routes built).
- **Prometheus `/metrics` & `/ready`**: HTTP 200 OK.
- **Docker Compose (`docker compose config -q`)**: Valid.
