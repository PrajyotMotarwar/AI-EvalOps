from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Generic, TypeVar

from evaluation_engine.schemas import ModuleEvaluationOutput

ConfigT = TypeVar("ConfigT")
InputT = TypeVar("InputT")


class BaseEvaluator(ABC, Generic[InputT, ConfigT]):
    """Abstract contract implemented by all four evaluation modules."""

    module_name: str

    @abstractmethod
    async def evaluate(
        self, payload: InputT, config: ConfigT | None = None, **kwargs: Any
    ) -> ModuleEvaluationOutput:
        """Execute an evaluation and return a normalized ModuleEvaluationOutput."""
