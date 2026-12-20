import os
from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import create_engine, String, ForeignKey, JSON, DateTime, Float, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def uid():
    return str(uuid4())


def now():
    return datetime.now(timezone.utc)


engine = create_engine(
    os.getenv("DATABASE_URL", "postgresql+psycopg://evalforge:evalforge-local-dev@127.0.0.1:15452/evalforge"),
    pool_pre_ping=True,
)
Session = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Entity(Base):
    __abstract__ = True
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class User(Entity):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)


class Workspace(Entity):
    __tablename__ = "workspaces"
    name: Mapped[str] = mapped_column(String(120))


class Membership(Entity):
    __tablename__ = "workspace_memberships"
    __table_args__ = (UniqueConstraint("workspace_id", "user_id"),)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(10))


class Project(Entity):
    __tablename__ = "projects"
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))


class Credential(Entity):
    __tablename__ = "api_keys"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id"), index=True)
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked: Mapped[bool] = mapped_column(default=False)


class Scoped(Entity):
    __abstract__ = True
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)


class Dataset(Scoped):
    __tablename__ = "datasets"
    name: Mapped[str] = mapped_column(String(120))


class DatasetVersion(Entity):
    __tablename__ = "dataset_versions"
    __table_args__ = (UniqueConstraint("dataset_id", "number"),)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id"), index=True)
    number: Mapped[int]
    count: Mapped[int]


class Case(Entity):
    __tablename__ = "evaluation_cases"
    __table_args__ = (UniqueConstraint("version_id", "case_id"),)
    version_id: Mapped[str] = mapped_column(ForeignKey("dataset_versions.id"), index=True)
    case_id: Mapped[str] = mapped_column(String(120))
    data: Mapped[dict] = mapped_column(JSON)


class Provider(Scoped):
    __tablename__ = "provider_configs"
    name: Mapped[str] = mapped_column(String(120))
    settings: Mapped[dict] = mapped_column(JSON)


class Prompt(Scoped):
    __tablename__ = "prompt_templates"
    name: Mapped[str] = mapped_column(String(120))
    approved_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("prompt_versions.id", use_alter=True, name="fk_prompt_approved_version")
    )


class PromptVersion(Entity):
    __tablename__ = "prompt_versions"
    __table_args__ = (UniqueConstraint("prompt_id", "number"),)
    prompt_id: Mapped[str] = mapped_column(ForeignKey("prompt_templates.id"), index=True)
    number: Mapped[int]
    system: Mapped[str] = mapped_column(Text)
    template: Mapped[str] = mapped_column(Text)


class Config(Scoped):
    __tablename__ = "experiment_configs"
    name: Mapped[str] = mapped_column(String(120))
    dataset_version_id: Mapped[str] = mapped_column(ForeignKey("dataset_versions.id"))
    prompt_version_id: Mapped[str] = mapped_column(ForeignKey("prompt_versions.id"))
    settings: Mapped[dict] = mapped_column(JSON)


class Run(Scoped):
    __tablename__ = "evaluation_runs"
    config_id: Mapped[str] = mapped_column(ForeignKey("experiment_configs.id"))
    status: Mapped[str] = mapped_column(String(32), index=True, default="QUEUED")
    total: Mapped[int]
    requests: Mapped[int] = mapped_column(default=0)
    notes: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str | None] = mapped_column(Text)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Result(Entity):
    __tablename__ = "case_results"
    __table_args__ = (UniqueConstraint("run_id", "case_id"),)
    run_id: Mapped[str] = mapped_column(ForeignKey("evaluation_runs.id"), index=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("evaluation_cases.id"))
    status: Mapped[str] = mapped_column(String(24), default="PENDING")
    response: Mapped[dict | None] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(default=0)


class MetricResult(Entity):
    __tablename__ = "metric_results"
    __table_args__ = (UniqueConstraint("result_id", "metric"),)
    result_id: Mapped[str] = mapped_column(ForeignKey("case_results.id"), index=True)
    metric: Mapped[str] = mapped_column(String(64))
    version: Mapped[str] = mapped_column(String(16))
    score: Mapped[float | None] = mapped_column(Float)
    evidence: Mapped[dict] = mapped_column(JSON)


class Baseline(Scoped):
    __tablename__ = "baselines"
    name: Mapped[str] = mapped_column(String(120))
    run_id: Mapped[str] = mapped_column(ForeignKey("evaluation_runs.id"))


class Policy(Scoped):
    __tablename__ = "regression_policies"
    name: Mapped[str] = mapped_column(String(120))
    thresholds: Mapped[dict] = mapped_column(JSON)


class Gate(Scoped):
    __tablename__ = "regression_results"
    baseline_id: Mapped[str] = mapped_column(ForeignKey("baselines.id"))
    policy_id: Mapped[str] = mapped_column(ForeignKey("regression_policies.id"))
    candidate_id: Mapped[str] = mapped_column(ForeignKey("evaluation_runs.id"))
    report: Mapped[dict] = mapped_column(JSON)


class Trace(Scoped):
    __tablename__ = "agent_traces"
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(16))
    data: Mapped[dict] = mapped_column(JSON)


class Span(Entity):
    __tablename__ = "trace_spans"
    __table_args__ = (UniqueConstraint("trace_id", "span_id"),)
    trace_id: Mapped[str] = mapped_column(ForeignKey("agent_traces.id"), index=True)
    span_id: Mapped[str] = mapped_column(String(120))
    parent_id: Mapped[str | None] = mapped_column(String(120))
    data: Mapped[dict] = mapped_column(JSON)


class Audit(Entity):
    __tablename__ = "audit_events"
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(120))
    target_id: Mapped[str] = mapped_column(String(36))


class RubricVersion(Scoped):
    __tablename__ = "rubric_versions"
    __table_args__ = (UniqueConstraint("project_id", "name", "number"),)
    name: Mapped[str] = mapped_column(String(120))
    number: Mapped[int]
    criteria: Mapped[str] = mapped_column(Text)
    scoring_guidance: Mapped[str] = mapped_column(Text)


class ImportJob(Scoped):
    __tablename__ = "import_jobs"
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id"), index=True)
    status: Mapped[str] = mapped_column(String(24), index=True, default="QUEUED")
    format: Mapped[str] = mapped_column(String(10))
    content: Mapped[str | None] = mapped_column(Text)
    processed: Mapped[int] = mapped_column(default=0)
    total: Mapped[int | None]
    version_id: Mapped[str | None] = mapped_column(ForeignKey("dataset_versions.id"))
    error: Mapped[str | None] = mapped_column(Text)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
