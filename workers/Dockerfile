FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/apps/backend:/app/packages/evaluation_engine/src:/app/packages/model_gateway/src:/app/packages/rag_evaluation/src:/app/packages/hallucination_detector/src:/app/packages/llm_judge/src:/app/packages/prompt_testing/src:/app/packages/document_processing/src:/app/packages/experiment_tracking/src:/app/packages/sdk/src

RUN apt-get update && apt-get install -y --no-install-recommends build-essential && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY packages ./packages
COPY workers ./workers
COPY apps/backend ./apps/backend

RUN pip install --no-cache-dir -e .

CMD ["celery", "-A", "workers.celery_app", "worker", "--loglevel=info"]
