from __future__ import annotations

import asyncio
import json
import os
import time
from enum import StrEnum
from typing import Any

import httpx
import litellm
from pydantic import BaseModel, Field

from evaluation_engine.schemas import MetricMeasurementType


class ModelProvider(StrEnum):
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GEMINI = "gemini"
    GROQ = "groq"
    OPENROUTER = "openrouter"
    DEEPSEEK = "deepseek"
    MISTRAL = "mistral"
    HUGGINGFACE = "huggingface"
    OLLAMA = "ollama"
    DETERMINISTIC_TEST = "deterministic_test"


class GatewayRequest(BaseModel):
    provider: ModelProvider
    model_identifier: str
    messages: list[dict[str, str]]
    temperature: float = 0.0
    max_tokens: int | None = 1024
    top_p: float = 1.0
    timeout_seconds: float = 60.0
    json_mode: bool = False
    api_key: str | None = None
    base_url: str | None = None
    input_cost_per_1k: float | None = None
    output_cost_per_1k: float | None = None
    extra_params: dict[str, Any] = Field(default_factory=dict)


class GatewayResponse(BaseModel):
    provider: ModelProvider
    model_identifier: str
    content: str
    latency_ms: float
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    token_measurement_type: MetricMeasurementType = MetricMeasurementType.UNAVAILABLE
    cost_usd: float | None = None
    cost_measurement_type: MetricMeasurementType = MetricMeasurementType.UNAVAILABLE
    finish_reason: str | None = None
    error_classification: str | None = None


def _litellm_model_name(provider: ModelProvider, model_identifier: str) -> str:
    prefix_map = {
        ModelProvider.OPENAI: "",
        ModelProvider.ANTHROPIC: "anthropic/",
        ModelProvider.GEMINI: "gemini/",
        ModelProvider.GROQ: "groq/",
        ModelProvider.OPENROUTER: "openrouter/",
        ModelProvider.DEEPSEEK: "deepseek/",
        ModelProvider.MISTRAL: "mistral/",
        ModelProvider.HUGGINGFACE: "huggingface/",
        ModelProvider.OLLAMA: "ollama/",
    }
    prefix = prefix_map.get(provider, "")
    if prefix and not model_identifier.startswith(prefix):
        return f"{prefix}{model_identifier}"
    return model_identifier


class UnifiedModelGateway:
    """Adapter around LiteLLM and local Ollama with concurrency control, retries, and honest telemetry."""

    def __init__(self, max_concurrency: int = 8, max_retries: int = 2) -> None:
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._max_retries = max_retries

    async def generate(self, request: GatewayRequest) -> GatewayResponse:
        if request.provider == ModelProvider.DETERMINISTIC_TEST:
            return self._deterministic_response(request)

        if request.provider == ModelProvider.OLLAMA:
            return await self._generate_ollama(request)

        async with self._semaphore:
            last_exc: Exception | None = None
            for attempt in range(self._max_retries + 1):
                start = time.perf_counter()
                try:
                    model_name = _litellm_model_name(request.provider, request.model_identifier)
                    kwargs: dict[str, Any] = {
                        "model": model_name,
                        "messages": request.messages,
                        "temperature": request.temperature,
                        "top_p": request.top_p,
                        "timeout": request.timeout_seconds,
                    }
                    if request.max_tokens is not None:
                        kwargs["max_tokens"] = request.max_tokens
                    if request.api_key:
                        kwargs["api_key"] = request.api_key
                    if request.base_url:
                        kwargs["api_base"] = request.base_url
                    if request.json_mode:
                        kwargs["response_format"] = {"type": "json_object"}
                    kwargs.update(request.extra_params)

                    resp = await litellm.acompletion(**kwargs)
                    latency_ms = (time.perf_counter() - start) * 1000.0
                    choice = resp.choices[0]
                    content = choice.message.content or ""
                    usage = getattr(resp, "usage", None)

                    prompt_tokens = getattr(usage, "prompt_tokens", None) if usage else None
                    completion_tokens = getattr(usage, "completion_tokens", None) if usage else None
                    total_tokens = getattr(usage, "total_tokens", None) if usage else None
                    token_type = (
                        MetricMeasurementType.MEASURED
                        if total_tokens is not None
                        else MetricMeasurementType.UNAVAILABLE
                    )

                    cost_usd: float | None = None
                    cost_type = MetricMeasurementType.UNAVAILABLE
                    if request.provider == ModelProvider.OLLAMA:
                        cost_usd = 0.0
                        cost_type = MetricMeasurementType.MEASURED
                    elif (
                        prompt_tokens is not None
                        and completion_tokens is not None
                        and request.input_cost_per_1k is not None
                        and request.output_cost_per_1k is not None
                    ):
                        cost_usd = round(
                            (prompt_tokens / 1000.0) * request.input_cost_per_1k
                            + (completion_tokens / 1000.0) * request.output_cost_per_1k,
                            8,
                        )
                        cost_type = MetricMeasurementType.MEASURED

                    return GatewayResponse(
                        provider=request.provider,
                        model_identifier=request.model_identifier,
                        content=content,
                        latency_ms=round(latency_ms, 2),
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        total_tokens=total_tokens,
                        token_measurement_type=token_type,
                        cost_usd=cost_usd,
                        cost_measurement_type=cost_type,
                        finish_reason=getattr(choice, "finish_reason", None),
                    )
                except Exception as exc:  # noqa: BLE001
                    last_exc = exc
                    if attempt < self._max_retries:
                        await asyncio.sleep(0.5 * (2**attempt))

            raise RuntimeError(
                f"Model gateway failed for {request.provider.value}:{request.model_identifier}: {last_exc}"
            )

    async def _generate_ollama(self, request: GatewayRequest) -> GatewayResponse:
        base_url = (
            request.base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        ).rstrip("/")
        payload: dict[str, Any] = {
            "model": request.model_identifier,
            "messages": request.messages,
            "stream": False,
            "options": {
                "temperature": request.temperature,
                "top_p": request.top_p,
            },
        }
        if request.max_tokens is not None:
            payload["options"]["num_predict"] = request.max_tokens
        if request.json_mode:
            payload["format"] = "json"

        async with self._semaphore:
            last_exc: Exception | None = None
            for attempt in range(self._max_retries + 1):
                start = time.perf_counter()
                try:
                    async with httpx.AsyncClient(timeout=request.timeout_seconds) as client:
                        resp = await client.post(f"{base_url}/api/chat", json=payload)
                        resp.raise_for_status()
                        data = resp.json()
                    latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
                    content = data.get("message", {}).get("content", "")
                    p_tok = data.get("prompt_eval_count")
                    c_tok = data.get("eval_count")
                    total_tok = (p_tok + c_tok) if (p_tok is not None and c_tok is not None) else None
                    return GatewayResponse(
                        provider=ModelProvider.OLLAMA,
                        model_identifier=request.model_identifier,
                        content=content,
                        latency_ms=latency_ms,
                        prompt_tokens=p_tok,
                        completion_tokens=c_tok,
                        total_tokens=total_tok,
                        token_measurement_type=(
                            MetricMeasurementType.MEASURED
                            if total_tok is not None
                            else MetricMeasurementType.UNAVAILABLE
                        ),
                        cost_usd=0.0,
                        cost_measurement_type=MetricMeasurementType.MEASURED,
                        finish_reason=data.get("done_reason", "stop"),
                    )
                except Exception as exc:  # noqa: BLE001
                    last_exc = exc
                    if attempt < self._max_retries:
                        await asyncio.sleep(0.5 * (2**attempt))

            raise RuntimeError(f"Ollama gateway failed for {request.model_identifier}: {last_exc}")

    def _deterministic_response(self, request: GatewayRequest) -> GatewayResponse:
        """Deterministic test provider for automated tests without external APIs."""
        last_user = ""
        for msg in reversed(request.messages):
            if msg.get("role") == "user":
                last_user = msg.get("content", "")
                break

        if request.json_mode:
            content = json.dumps(
                {
                    "status": "ok",
                    "echo": last_user[:200],
                    "scores": {"accuracy": 4.0, "relevance": 4.5},
                    "explanation": "Deterministic test evaluation output.",
                }
            )
        else:
            content = f"[deterministic:{request.model_identifier}] {last_user[:300]}"

        p_tok = max(1, len(" ".join(m.get("content", "") for m in request.messages).split()))
        c_tok = max(1, len(content.split()))
        return GatewayResponse(
            provider=request.provider,
            model_identifier=request.model_identifier,
            content=content,
            latency_ms=1.5,
            prompt_tokens=p_tok,
            completion_tokens=c_tok,
            total_tokens=p_tok + c_tok,
            token_measurement_type=MetricMeasurementType.ESTIMATED,
            cost_usd=0.0,
            cost_measurement_type=MetricMeasurementType.MEASURED,
            finish_reason="stop",
        )

    async def discover_ollama_models(self, base_url: str = "http://localhost:11434") -> list[dict[str, Any]]:
        url = f"{base_url.rstrip('/')}/api/tags"
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            data = resp.json()
            return data.get("models", [])

    async def test_connection(
        self,
        provider: ModelProvider,
        model_identifier: str,
        api_key: str | None = None,
        base_url: str | None = None,
    ) -> dict[str, Any]:
        if provider == ModelProvider.OLLAMA:
            models = await self.discover_ollama_models(base_url or "http://localhost:11434")
            names = [m.get("name") for m in models]
            return {
                "connected": True,
                "provider": provider.value,
                "model_available": model_identifier in names,
                "discovered_models": names,
            }

        req = GatewayRequest(
            provider=provider,
            model_identifier=model_identifier,
            messages=[{"role": "user", "content": "Reply with OK."}],
            max_tokens=16,
            api_key=api_key,
            base_url=base_url,
        )
        res = await self.generate(req)
        return {
            "connected": True,
            "provider": provider.value,
            "latency_ms": res.latency_ms,
            "sample_output": res.content[:100],
        }
