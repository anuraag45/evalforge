import math
import re
from typing import Literal, Any
from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator
from datetime import datetime
from jsonschema import Draft202012Validator


def _reject_non_finite(node):
    if isinstance(node, float) and not math.isfinite(node):
        raise ValueError("Non-finite numbers (NaN, Infinity) are not allowed")
    if isinstance(node, dict):
        for child in node.values():
            _reject_non_finite(child)
    elif isinstance(node, (list, tuple)):
        for child in node:
            _reject_non_finite(child)


GEMINI_MODEL = re.compile(r"gemini-[A-Za-z0-9._-]+")


class Strict(BaseModel):
    # The request JSON parser accepts NaN/Infinity, but PostgreSQL json columns cannot store them.
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    @model_validator(mode="before")
    @classmethod
    def finite_numbers(cls, data):
        _reject_non_finite(data)
        return data


class Login(Strict):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=10, max_length=200)


class Name(Strict):
    name: str = Field(min_length=1, max_length=120)


class MembershipInput(Strict):
    email: str
    role: Literal["owner", "member"] = "member"


class ToolCall(Strict):
    name: str
    arguments: dict = {}


class Context(Strict):
    id: str
    text: str
    rank: int | None = None


class CaseInput(Strict):
    id: str = Field(min_length=1, max_length=120)
    input: str = Field(min_length=1, max_length=20000)
    reference_answer: str | None = None
    expected_output: str | None = None
    contexts: list[Context] | None = None
    expected_document_ids: list[str] | None = None
    retrieved_document_ids: list[str] | None = None
    expected_citations: list[str] | None = None
    expected_tool_calls: list[ToolCall] | None = None
    json_schema: dict | None = None
    tags: list[str] = []
    metadata: dict = {}

    @field_validator("json_schema")
    @classmethod
    def validate_schema(cls, value):
        if value is None:
            return value

        def walk(node):
            if isinstance(node, dict):
                for key, child in node.items():
                    if key in ("$ref", "$dynamicRef", "$recursiveRef") and (
                        not isinstance(child, str) or not child.startswith("#")
                    ):
                        raise ValueError("Only local JSON schema references are allowed")
                    walk(child)
            elif isinstance(node, list):
                for child in node:
                    walk(child)

        walk(value)
        try:
            Draft202012Validator.check_schema(value)
        except Exception as exc:
            raise ValueError("Invalid JSON Schema") from exc
        return value


class ImportInput(Strict):
    format: Literal["jsonl", "csv"]
    content: str = Field(max_length=5_000_000)


class DatasetCases(Strict):
    cases: list[CaseInput] = Field(min_length=1, max_length=10000)


class ProviderInput(Name):
    kind: Literal["fixture", "openai", "anthropic", "gemini"]
    model: str = Field(min_length=1, max_length=120)
    temperature: float = Field(default=0, ge=0, le=2)
    max_tokens: int = Field(default=512, ge=1, le=8192)
    timeout: float = Field(default=30, gt=0, le=120)
    retries: int = Field(default=0, ge=0, le=3)
    concurrency: int = Field(default=4, ge=1, le=16)
    input_price: float = Field(default=0, ge=0, le=1000)
    output_price: float = Field(default=0, ge=0, le=1000)

    @model_validator(mode="after")
    def validate_model(self):
        # Same rule the adapter enforces before building the request URL; reject early instead of per case.
        if self.kind == "gemini" and not GEMINI_MODEL.fullmatch(self.model):
            raise ValueError("Invalid Gemini model identifier")
        return self


class PromptInput(Strict):
    system: str = Field(default="", max_length=20000)
    template: str = Field(min_length=1, max_length=20000)


class RunInput(Name):
    dataset_version_id: str
    prompt_version_id: str
    provider_id: str
    metrics: list[str] = Field(min_length=1, max_length=18)
    max_requests: int = Field(default=1000, ge=1, le=100000)
    max_cost: float | None = Field(default=None, gt=0)
    concurrency: int = Field(default=1, ge=1, le=16)
    k: int = Field(default=5, ge=1, le=100)
    judge_provider_id: str | None = None
    rubric_version_ids: list[str] = Field(default_factory=list, max_length=10)


class Notes(Strict):
    notes: str = Field(max_length=10000)


class BaselineInput(Name):
    run_id: str


class PolicyInput(Name):
    minimum_exact_match: float | None = Field(default=None, ge=0, le=1)
    maximum_quality_drop: float | None = Field(default=None, ge=0, le=1)
    maximum_p95_latency_ms: float | None = Field(default=None, ge=0)
    maximum_estimated_cost_per_case: float | None = Field(default=None, ge=0)
    minimum_json_schema_success_rate: float | None = Field(default=None, ge=0, le=1)


class GateInput(Strict):
    baseline_id: str
    policy_id: str
    candidate_id: str


class SpanInput(Strict):
    id: str = Field(min_length=1, max_length=120)
    parent_id: str | None = None
    name: str
    kind: Literal["agent", "llm", "tool", "retrieval"]
    started_at: datetime
    ended_at: datetime
    duration_ms: float = Field(ge=0)
    tokens: int = Field(default=0, ge=0)
    arguments: dict = {}
    error: str | None = None
    retries: int = Field(default=0, ge=0)
    response: str | None = None

    @model_validator(mode="after")
    def validate_time(self):
        if self.started_at.tzinfo is None or self.ended_at.tzinfo is None:
            raise ValueError("Span timestamps must include a timezone")
        if self.ended_at < self.started_at:
            raise ValueError("Span end precedes start")
        return self


class RetrievedDocument(Strict):
    id: str
    text: str | None = None
    rank: int = Field(default=1, ge=1)


class RagInput(BaseModel):
    model_config = ConfigDict(extra="allow")
    question: str | None = None
    answer: str
    retrieved_documents: list[RetrievedDocument]
    contexts: list[Context] | None = None
    expected_relevant_documents: list[str] | None = None
    expected_citations: list[str] | None = None
    citations: list[str] | None = None
    reference_answer: str | None = None


class TraceInput(Name):
    kind: Literal["agent", "rag"]
    data: dict[str, Any] = {}
    spans: list[SpanInput] = Field(default=[], max_length=1000)


class RubricInput(Name):
    criteria: str = Field(min_length=10, max_length=4000)
    scoring_guidance: str = Field(min_length=10, max_length=4000)
