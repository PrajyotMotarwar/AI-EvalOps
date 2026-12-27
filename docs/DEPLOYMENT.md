# AI EvalOps — Deployment & Operations Guide

## 1. Local Docker Compose (Windows Docker Desktop + WSL2 & Linux)
```bash
cp .env.example .env
docker compose up --build
```
- **Frontend**: http://localhost:3000
- **Backend API & OpenAPI**: http://localhost:8000/docs
- **Qdrant Dashboard**: http://localhost:6333/dashboard

### Connecting Docker to Host Ollama
`docker-compose.yml` configures `OLLAMA_BASE_URL=http://host.docker.internal:11434` with `extra_hosts: ["host.docker.internal:host-gateway"]` so backend and Celery containers reach Ollama running on your Windows or Linux host without running Ollama inside a container.

### Optional Monitoring Profile
Start Prometheus, Grafana, and MLflow only when needed:
```bash
docker compose --profile monitoring up --build
```

## 2. Database Backup & Restore
**Backup PostgreSQL:**
```bash
docker exec evalops-postgres pg_dump -U evalops evalops > backup_evalops.sql
```
**Restore PostgreSQL:**
```bash
cat backup_evalops.sql | docker exec -i evalops-postgres psql -U evalops -d evalops
```

## 3. Optional Hosted Deployment
- **Frontend**: Vercel (`apps/frontend`, set `NEXT_PUBLIC_API_URL` and `NEXT_PUBLIC_WS_URL`).
- **Backend & Workers**: Render (Web Service for `apps/backend/Dockerfile`, Background Worker for `workers/Dockerfile`).
- **Database**: Supabase PostgreSQL (`DATABASE_URL` / `DATABASE_SYNC_URL`).
- **Vector Store**: Qdrant Cloud (`QDRANT_URL`, `QDRANT_API_KEY`).
- **Note**: Free-tier hosted services cannot reach a local `localhost:11434` Ollama instance; use a cloud provider key or self-hosted tunnel for remote deployments.
