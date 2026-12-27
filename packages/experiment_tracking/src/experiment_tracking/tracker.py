from __future__ import annotations

import os
from typing import Any


def log_experiment_optional(
    experiment_name: str,
    parameters: dict[str, Any],
    metrics: dict[str, float],
) -> str | None:
    """Optionally forward experiment metadata to MLflow if MLFLOW_TRACKING_URI is configured."""
    tracking_uri = os.getenv("MLFLOW_TRACKING_URI", "").strip()
    if not tracking_uri:
        return None
    try:
        import mlflow

        mlflow.set_tracking_uri(tracking_uri)
        mlflow.set_experiment(experiment_name)
        with mlflow.start_run() as run:
            mlflow.log_params({k: str(v)[:250] for k, v in parameters.items()})
            mlflow.log_metrics({k: float(v) for k, v in metrics.items() if v is not None})
            return run.info.run_id
    except Exception:
        return None


def trace_evaluation_langfuse(
    *,
    name: str,
    module: str,
    model_id: str | None,
    scores: dict[str, float | None],
    metadata: dict[str, Any] | None = None,
) -> bool:
    """Send a sanitized evaluation trace and scores to Langfuse (never logs secrets or raw docs)."""
    pub = os.getenv("LANGFUSE_PUBLIC_KEY", "").strip()
    sec = os.getenv("LANGFUSE_SECRET_KEY", "").strip()
    host = os.getenv("LANGFUSE_BASE_URL", os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com")).strip()
    if not pub or not sec:
        return False
    try:
        from langfuse import Langfuse

        lf = Langfuse(public_key=pub, secret_key=sec, host=host)
        with lf.start_as_current_span(
            name=name,
            metadata={"module": module, "model_id": model_id, **(metadata or {})},
        ) as span:
            for metric_name, val in scores.items():
                if val is not None:
                    span.score(name=metric_name, value=float(val))
        lf.flush()
        return True
    except Exception:
        return False
