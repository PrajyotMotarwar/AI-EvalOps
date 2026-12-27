from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class CredentialCreate(BaseModel):
    provider: str = Field(min_length=2, max_length=60)
    name: str = Field(min_length=2, max_length=120)
    api_key: str = Field(min_length=1)
    base_url: str | None = None


class CredentialResponse(BaseModel):
    id: str
    workspace_id: str
    provider: str
    name: str
    base_url: str | None
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class AIModelCreate(BaseModel):
    provider: str = Field(min_length=2, max_length=60)
    model_identifier: str = Field(min_length=1, max_length=200)
    display_name: str = Field(min_length=1, max_length=200)
    family: str | None = None
    credential_id: str | None = None
    base_url: str | None = None
    context_window: int | None = None
    supports_streaming: bool = True
    supports_json_mode: bool = True
    input_cost_per_1k: float | None = None
    output_cost_per_1k: float | None = None
    is_local: bool = False


class AIModelResponse(BaseModel):
    id: str
    workspace_id: str
    provider: str
    model_identifier: str
    display_name: str
    family: str | None
    credential_id: str | None
    base_url: str | None
    context_window: int | None
    supports_streaming: bool
    supports_json_mode: bool
    input_cost_per_1k: float | None
    output_cost_per_1k: float | None
    is_local: bool
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ModelConnectionTestRequest(BaseModel):
    provider: str
    model_identifier: str
    credential_id: str | None = None
    base_url: str | None = None


class DatasetSampleInput(BaseModel):
    input_question: str = Field(min_length=1)
    expected_answer: str | None = None
    generated_answer: str | None = None
    retrieved_context: list[str] = Field(default_factory=list)
    reference_context: list[str] = Field(default_factory=list)
    source_document_ids: list[str] = Field(default_factory=list)
    evaluation_criteria: dict[str, Any] = Field(default_factory=dict)
    expected_output_format: str | None = None
    sample_metadata: dict[str, Any] = Field(default_factory=dict)


class DatasetCreate(BaseModel):
    project_id: str
    name: str = Field(min_length=2, max_length=180)
    description: str | None = None
    source_type: str = "manual"
    samples: list[DatasetSampleInput] = Field(default_factory=list)


class DatasetResponse(BaseModel):
    id: str
    workspace_id: str
    project_id: str
    name: str
    description: str | None
    source_type: str
    created_at: datetime

    model_config = {"from_attributes": True}


class DatasetVersionResponse(BaseModel):
    id: str
    dataset_id: str
    version_number: int
    sample_count: int
    schema_summary: dict[str, Any]
    checksum: str
    created_at: datetime

    model_config = {"from_attributes": True}


class DatasetSampleResponse(BaseModel):
    id: str
    dataset_version_id: str
    sample_index: int
    input_question: str
    expected_answer: str | None
    generated_answer: str | None
    retrieved_context: list[str]
    reference_context: list[str]
    source_document_ids: list[str]
    evaluation_criteria: dict[str, Any]
    expected_output_format: str | None
    sample_metadata: dict[str, Any]

    model_config = {"from_attributes": True}
