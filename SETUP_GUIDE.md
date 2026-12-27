# AI EvalOps — Setup Guide (Windows & Docker)

## 1. Prerequisites
- Python 3.11+ (`uv` recommended)
- Node.js 22 LTS + `pnpm` 9+
- Docker Desktop (WSL2 backend on Windows)
- Optional: Ollama for local inference (`ollama pull llama3.1:8b`)

## 2. Environment Configuration
1. Copy `.env.example` to `.env` (never commit `.env`):
   ```powershell
   Copy-Item .env.example .env
   ```
2. Generate `JWT_SECRET_KEY`, `CREDENTIAL_ENCRYPTION_KEY` (Fernet), and `GRAFANA_ADMIN_PASSWORD`.
3. Add your cloud credentials:
   - **Database**: `DATABASE_URL`, `DATABASE_SYNC_URL`, `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY`
   - **Vector Store**: `UPSTASH_VECTOR_REST_URL`, `UPSTASH_VECTOR_REST_TOKEN` (index dimension: 384)
   - **Redis / Celery**: `REDIS_URL` (`rediss://...`), `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `UPSTASH_REDIS_REST_URL`, `UPSTASH_REDIS_REST_TOKEN`
   - **AI Providers**: `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `MISTRAL_API_KEY`, `HF_TOKEN`
   - **Observability**: `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL`

## 3. Install Dependencies
```powershell
uv venv --python 3.11 .venv
uv pip install -e ".[dev]" --python .venv/Scripts/python.exe
cd apps/frontend; pnpm install
```

## 4. Start Services
**Local Development:**
```powershell
# Terminal 1: Backend (http://localhost:8000, Swagger at /docs)
.venv/Scripts/uvicorn app.main:app --app-dir apps/backend --reload --port 8000

# Terminal 2: Frontend (http://localhost:3000)
cd apps/frontend; pnpm dev

# Terminal 3 (optional): Celery worker
.venv/Scripts/celery -A workers.celery_app worker --loglevel=info
```

**Docker Compose (Cloud-backed):**
```powershell
docker compose up --build
```
**With Optional Monitoring (MLflow :5000, Prometheus :9090, Grafana :3001):**
```powershell
docker compose --profile monitoring up --build
```
