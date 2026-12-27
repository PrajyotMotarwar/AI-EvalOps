from __future__ import annotations

import os
import ssl

from celery import Celery

broker_url = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/1")
result_backend = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/2")

celery_app = Celery(
    "evalops_workers",
    broker=broker_url,
    backend=result_backend,
    include=["workers.tasks"],
)

ssl_opts = {"ssl_cert_reqs": ssl.CERT_REQUIRED} if broker_url.startswith("rediss://") else None

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_time_limit=1800,
    result_expires=3600,
    broker_pool_limit=1,
    worker_send_task_events=False,
    task_send_sent_event=False,
    broker_use_ssl=ssl_opts,
    redis_backend_use_ssl=ssl_opts if result_backend.startswith("rediss://") else None,
)
