from datetime import datetime
from typing import Generic, TypeVar, Any, Literal
from pydantic import BaseModel, ConfigDict


class EntityView(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    created_at: datetime


class NamedView(EntityView):
    name: str


class ProjectView(NamedView):
    workspace_id: str


class ScopedView(NamedView):
    project_id: str


class DatasetVersionView(EntityView):
    dataset_id: str
    number: int
    count: int


class PromptVersionView(EntityView):
    prompt_id: str
    number: int
    system: str
    template: str


class CredentialView(EntityView):
    user_id: str
    project_id: str | None
    name: str
    revoked: bool
    expires_at: datetime | None


class CreatedCredential(CredentialView):
    token: str


class AuthView(BaseModel):
    token: str
    user_id: str
    workspace_id: str | None = None


class Statistics(BaseModel):
    count: int
    mean: float | None
    median: float | None
    p95: float | None
    sum: float | None
    distribution: list[float]


class Progress(BaseModel):
    success: int
    failed: int
    pending: int
    skipped: int = 0


class ExperimentConfigView(ScopedView):
    dataset_version_id: str
    prompt_version_id: str
    settings: dict[str, Any]


class RunView(ScopedView):
    config_id: str
    status: Literal[
        "QUEUED", "RUNNING", "CANCEL_REQUESTED", "CANCELLED", "COMPLETED", "COMPLETED_WITH_ERRORS", "FAILED"
    ]
    total: int
    requests: int
    notes: str
    error: str | None
    finished_at: datetime | None
    config: ExperimentConfigView
    progress: Progress
    metrics: dict[str, Statistics]


class CaseResultView(EntityView):
    run_id: str
    case_id: str
    status: Literal["PENDING", "SUCCESS", "ERROR", "SKIPPED"]
    attempts: int
    response: dict | None
    error: str | None
    case: dict
    metrics: dict


class ExportView(BaseModel):
    run: RunView
    items: list[CaseResultView]


class PolicyView(ScopedView):
    thresholds: dict[str, float]


class BaselineView(ScopedView):
    run_id: str


class GateView(EntityView):
    project_id: str
    baseline_id: str
    policy_id: str
    candidate_id: str
    report: dict


class TraceView(ScopedView):
    kind: Literal["agent", "rag"]
    data: dict


T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    offset: int
    limit: int


class RubricVersionView(ScopedView):
    number: int
    criteria: str
    scoring_guidance: str


class ImportJobView(EntityView):
    project_id: str
    dataset_id: str
    format: Literal["jsonl", "csv"]
    status: Literal["QUEUED", "RUNNING", "COMPLETED", "FAILED"]
    processed: int
    total: int | None
    version_id: str | None
    error: str | None
    finished_at: datetime | None


class ImportHistory(BaseModel):
    items: list[ImportJobView]
