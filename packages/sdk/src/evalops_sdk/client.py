from __future__ import annotations

from typing import Any

import httpx


class EvalOpsClient:
    """Lightweight Python SDK for integrating external AI apps with AI EvalOps."""

    def __init__(self, base_url: str, api_key: str, workspace_id: str, timeout: float = 30.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.workspace_id = workspace_id
        self._headers = {"X-API-Key": api_key, "Content-Type": "application/json"}
        self._timeout = timeout

    def evaluate_rag(
        self,
        *,
        project_id: str,
        question: str,
        generated_answer: str,
        retrieved_contexts: list[str],
        reference_answer: str | None = None,
        model_id: str | None = None,
    ) -> dict[str, Any]:
        with httpx.Client(timeout=self._timeout) as client:
            resp = client.post(
                f"{self.base_url}/workspaces/{self.workspace_id}/evaluations/rag",
                headers=self._headers,
                json={
                    "project_id": project_id,
                    "question": question,
                    "generated_answer": generated_answer,
                    "retrieved_contexts": retrieved_contexts,
                    "reference_answer": reference_answer,
                    "model_id": model_id,
                },
            )
            resp.raise_for_status()
            return resp.json()

    def check_hallucinations(
        self,
        *,
        project_id: str,
        response_text: str,
        source_passages: list[dict[str, Any]],
        model_id: str | None = None,
    ) -> dict[str, Any]:
        with httpx.Client(timeout=self._timeout) as client:
            resp = client.post(
                f"{self.base_url}/workspaces/{self.workspace_id}/evaluations/hallucination",
                headers=self._headers,
                json={
                    "project_id": project_id,
                    "response_text": response_text,
                    "source_passages": source_passages,
                    "model_id": model_id,
                },
            )
            resp.raise_for_status()
            return resp.json()

    def evaluate_judge(
        self,
        *,
        project_id: str,
        question: str,
        response_a: str,
        response_b: str | None = None,
        mode: str = "pointwise",
    ) -> dict[str, Any]:
        with httpx.Client(timeout=self._timeout) as client:
            resp = client.post(
                f"{self.base_url}/workspaces/{self.workspace_id}/evaluations/judge",
                headers=self._headers,
                json={
                    "project_id": project_id,
                    "question": question,
                    "response_a": response_a,
                    "response_b": response_b,
                    "mode": mode,
                },
            )
            resp.raise_for_status()
            return resp.json()

    def check_quality_gate(self, gate_id: str, run_id: str) -> dict[str, Any]:
        with httpx.Client(timeout=self._timeout) as client:
            resp = client.post(
                f"{self.base_url}/workspaces/{self.workspace_id}/quality-gates/{gate_id}/evaluate/{run_id}",
                headers=self._headers,
            )
            resp.raise_for_status()
            return resp.json()

    def get_evaluation_status(self, run_id: str) -> dict[str, Any]:
        with httpx.Client(timeout=self._timeout) as client:
            resp = client.get(
                f"{self.base_url}/workspaces/{self.workspace_id}/evaluations/{run_id}",
                headers=self._headers,
            )
            resp.raise_for_status()
            return resp.json()
