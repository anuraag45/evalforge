import difflib
import ipaddress
import json
import logging
import os
import re
import time
from collections import Counter, defaultdict
from fastapi import FastAPI, Depends, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select, text, inspect, func
from sqlalchemy.exc import IntegrityError, OperationalError
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from redis import Redis
from . import db as models
from .db import (
    User,
    Workspace,
    Membership,
    Project,
    Credential,
    Dataset,
    DatasetVersion,
    Case,
    Provider,
    Prompt,
    PromptVersion,
    Config,
    Run,
    Result,
    MetricResult,
    Baseline,
    Policy,
    Gate,
    Trace,
    Span,
    Audit,
    RubricVersion,
    ImportJob,
)
from .schemas import (
    Login,
    Name,
    MembershipInput,
    DatasetCases,
    CaseInput,
    ImportInput,
    ProviderInput,
    PromptInput,
    RunInput,
    Notes,
    BaselineInput,
    PolicyInput,
    GateInput,
    TraceInput,
    RagInput,
    RubricInput,
)
from .security import get_db, authenticate, issue, passwords, member, project, scoped
from .metrics import METRICS, METRIC_REGISTRY, VERSION, score, aggregate, regression
from .providers import render, generate
from .worker import execute, execute_import, REDIS_URL, TERMINAL, app as celery_app
from .imports import parse_records, ImportFailure
from .responses import (
    AuthView,
    NamedView,
    ProjectView,
    ScopedView,
    DatasetVersionView,
    PromptVersionView,
    CredentialView,
    CreatedCredential,
    RunView,
    CaseResultView,
    ExportView,
    PolicyView,
    BaselineView,
    GateView,
    TraceView,
    RubricVersionView,
    ImportJobView,
    ImportHistory,
    Page,
)

from .configuration import validate_environment, trusted_proxy_config, reserved_demo_email, registration_allowed, live_request_limit
from .body_limit import BodyLimit
from starlette.concurrency import run_in_threadpool
from hashlib import sha256

validate_environment()
app = FastAPI(title="EvalForge API", version="1.1.0")
app.add_middleware(BodyLimit)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("WEB_ORIGIN", "http://localhost:13000")],
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
redis = Redis.from_url(REDIS_URL, socket_timeout=1)
log = logging.getLogger("evalforge")
P = "/api/v1"
D = Depends(get_db)
A = Depends(authenticate)


DUMMY_HASH = passwords.hash("evalforge-timing-equalizer")


def rate_limit_key(address: str) -> str:
    """Bucket identity for an address: IPv4-mapped IPv6 becomes IPv4, other IPv6 is reduced to its /64."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    if ip.version == 6:
        if ip.ipv4_mapped:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network((int(ip) >> 64 << 64, 64)))
    return str(ip)


def client_address(request: Request):
    """Client address for per-IP limits.

    Returns the TCP peer unless the peer is inside EVALFORGE_TRUSTED_PROXY_CIDRS and
    EVALFORGE_TRUSTED_PROXY_HOPS is at least 1. Then the client is the HOPS-th entry from the right of
    X-Forwarded-For. Entries to its left are client controlled and never read. A missing, short or
    invalid selected entry falls back to the peer.
    The caller must put this through rate_limit_key before using it as a bucket.
    """
    peer = request.client.host if request.client else "unknown"
    hops, networks = trusted_proxy_config()
    if hops < 1 or not networks:
        return peer
    try:
        peer_ip = ipaddress.ip_address(peer)
    except ValueError:
        return peer
    if not any(peer_ip in net for net in networks if net.version == peer_ip.version):
        return peer
    chain = [e.strip() for h in request.headers.getlist("x-forwarded-for") for e in h.split(",")]
    if len(chain) < hops:
        return peer
    try:
        return str(ipaddress.ip_address(chain[-hops]))
    except ValueError:
        return peer


@app.middleware("http")
async def request_log(request: Request, call_next):
    start = time.perf_counter()
    rid = models.uid()
    if (
        request.headers.get("content-length", "0").isdigit()
        and int(request.headers.get("content-length", "0")) > 8_000_000
    ):
        return JSONResponse({"detail": "Request exceeds size limit"}, 413)
    auth_request = request.url.path in (P + "/auth/login", P + "/auth/register")
    authorization = request.headers.get("authorization")
    if auth_request or (authorization and request.method in ("POST", "PATCH", "DELETE")):
        try:
            bucket = (
                "auth:" + rate_limit_key(client_address(request)) if auth_request else "write:" + sha256(authorization.encode()).hexdigest()
            )

            def limit():
                with redis.pipeline() as pipe:
                    return pipe.incr("ef:rate:" + bucket).expire("ef:rate:" + bucket, 60, nx=True).execute()[0]

            count = await run_in_threadpool(limit)
            if count > (30 if auth_request else 120):
                return JSONResponse({"detail": "Request rate limit exceeded"}, 429)
        except Exception:
            if auth_request:
                return JSONResponse({"detail": "Authentication temporarily unavailable"}, 503)
            # Authenticated state changes retain durable DB behavior during Redis outages.
    response = await call_next(request)
    response.headers["X-Request-ID"] = rid
    log.info(
        "request=%s method=%s path=%s status=%s latency_ms=%.1f",
        rid,
        request.method,
        request.url.path,
        response.status_code,
        (time.perf_counter() - start) * 1000,
    )
    return response


@app.exception_handler(OperationalError)
async def database_unavailable(request, exc):
    return JSONResponse({"detail": "Database temporarily unavailable"}, 503)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return JSONResponse(
        {"detail": [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]}, 422
    )


@app.exception_handler(IntegrityError)
async def conflict(request, exc):
    return JSONResponse({"detail": "Resource conflicts with an existing record"}, 409)


def serialize(obj):
    excluded = {"password_hash", "digest"}
    return {col.key: getattr(obj, col.key) for col in inspect(obj).mapper.column_attrs if col.key not in excluded}


def collection(db, cls, *filters, limit=100, offset=0):
    rows = db.scalars(select(cls).where(*filters).order_by(cls.created_at.desc(), cls.id).offset(offset).limit(limit))
    return {
        "items": [serialize(x) for x in rows],
        "total": db.scalar(select(func.count()).select_from(cls).where(*filters)),
        "offset": offset,
        "limit": limit,
    }


def add(db, obj):
    db.add(obj)
    db.flush()
    return obj


def audit(db, key, workspace_id, action, target):
    db.add(Audit(workspace_id=workspace_id, user_id=key.user_id, action=action, target_id=target))


def ensure_project(db, key, cls, id, pid):
    obj = scoped(db, key, cls, id)
    if obj.project_id != pid:
        raise HTTPException(404, "Resource not found")
    return obj


def version(db, key, cls, parent_cls, id, parent_field, pid):
    row = db.get(cls, id)
    if not row:
        raise HTTPException(404, "Version not found")
    ensure_project(db, key, parent_cls, getattr(row, parent_field), pid)
    return row


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready(db=D):
    try:
        db.execute(text("SELECT 1"))
        redis.ping()
        return {"status": "ready"}
    except Exception:
        raise HTTPException(503, "Dependencies unavailable")


@app.get(P + "/worker-health")
def worker_health(key=A):
    try:
        workers = celery_app.control.inspect(timeout=1).ping() or {}
        return {"status": "healthy" if workers else "unavailable", "workers": len(workers)}
    except Exception:
        return {"status": "unavailable", "workers": 0}


@app.post(P + "/auth/register", status_code=201, response_model=AuthView)
def register(data: Login, db=D):
    if not registration_allowed():
        raise HTTPException(403, "Registration is disabled")
    if reserved_demo_email(data.email) or (
        os.getenv("EVALFORGE_ENV") == "production" and data.password == "EvalForge-demo-local-2026"
    ):
        raise HTTPException(403, "Demo accounts are disabled in production")
    user = add(db, User(email=data.email.lower(), password_hash=passwords.hash(data.password)))
    workspace = add(db, Workspace(name="Personal workspace"))
    add(db, Membership(workspace_id=workspace.id, user_id=user.id, role="owner"))
    add(db, Project(workspace_id=workspace.id, name="Evaluation lab"))
    _, token = issue(db, user.id)
    db.commit()
    return {"token": token, "user_id": user.id, "workspace_id": workspace.id}


@app.post(P + "/auth/login", response_model=AuthView)
def login(data: Login, db=D):
    if reserved_demo_email(data.email) or (
        os.getenv("EVALFORGE_ENV") == "production" and data.password == "EvalForge-demo-local-2026"
    ):
        raise HTTPException(401, "Invalid credentials")
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    try:
        # Unknown emails verify against a dummy hash so response time does not reveal registration.
        if not passwords.verify(user.password_hash if user else DUMMY_HASH, data.password) or not user:
            raise ValueError()
    except Exception:
        raise HTTPException(401, "Invalid credentials")
    _, token = issue(db, user.id)
    db.commit()
    return {"token": token, "user_id": user.id}


@app.post(P + "/auth/logout")
def logout(db=D, key=A):
    key.revoked = True
    db.commit()
    return {"status": "revoked"}


@app.get(P + "/workspaces", response_model=Page[NamedView])
def workspaces(db=D, key=A):
    if key.project_id:
        raise HTTPException(403, "Session required")
    return collection(
        db, Workspace, Workspace.id.in_(select(Membership.workspace_id).where(Membership.user_id == key.user_id))
    )


@app.post(P + "/workspaces", status_code=201)
def create_workspace(data: Name, db=D, key=A):
    if key.project_id:
        raise HTTPException(403, "Session required")
    row = add(db, Workspace(name=data.name))
    add(db, Membership(workspace_id=row.id, user_id=key.user_id, role="owner"))
    db.commit()
    return serialize(row)


@app.get(P + "/workspaces/{wid}/members")
def members(wid: str, db=D, key=A):
    member(db, key, wid)
    return collection(db, Membership, Membership.workspace_id == wid)


@app.post(P + "/workspaces/{wid}/members", status_code=201)
def invite(wid: str, data: MembershipInput, db=D, key=A):
    member(db, key, wid, True)
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if not user:
        raise HTTPException(404, "User not found")
    row = add(db, Membership(workspace_id=wid, user_id=user.id, role=data.role))
    audit(db, key, wid, "member.added", row.id)
    db.commit()
    return serialize(row)


@app.get(P + "/workspaces/{wid}/projects", response_model=Page[ProjectView])
def projects(wid: str, db=D, key=A):
    member(db, key, wid)
    return collection(db, Project, Project.workspace_id == wid)


@app.post(P + "/workspaces/{wid}/projects", status_code=201)
def create_project(wid: str, data: Name, db=D, key=A):
    member(db, key, wid, True)
    row = add(db, Project(workspace_id=wid, name=data.name))
    audit(db, key, wid, "project.created", row.id)
    db.commit()
    return serialize(row)


@app.get(P + "/workspaces/{wid}/audit")
def audits(wid: str, db=D, key=A):
    member(db, key, wid, True)
    return collection(db, Audit, Audit.workspace_id == wid)


Q = P + "/projects/{pid}"


@app.get(Q + "/api-keys", response_model=Page[CredentialView])
def keys(pid: str, db=D, key=A):
    pr = project(db, key, pid)
    member(db, key, pr.workspace_id, True)
    return collection(db, Credential, Credential.project_id == pid)


@app.post(Q + "/api-keys", status_code=201, response_model=CreatedCredential)
def create_key(pid: str, data: Name, db=D, key=A):
    pr = project(db, key, pid)
    member(db, key, pr.workspace_id, True)
    obj, token = issue(db, key.user_id, pid, data.name)
    audit(db, key, pr.workspace_id, "key.created", obj.id)
    db.commit()
    return {**serialize(obj), "token": token}


@app.delete(Q + "/api-keys/{id}")
def revoke_key(pid: str, id: str, db=D, key=A):
    pr = project(db, key, pid)
    member(db, key, pr.workspace_id, True)
    obj = db.get(Credential, id)
    if not obj or obj.project_id != pid:
        raise HTTPException(404, "Key not found")
    obj.revoked = True
    audit(db, key, pr.workspace_id, "key.revoked", id)
    db.commit()
    return {"status": "revoked"}


@app.get(Q + "/datasets", response_model=Page[ScopedView])
def datasets(pid: str, db=D, key=A):
    project(db, key, pid)
    return collection(db, Dataset, Dataset.project_id == pid)


@app.post(Q + "/datasets", status_code=201)
def create_dataset(pid: str, data: Name, db=D, key=A):
    project(db, key, pid)
    row = add(db, Dataset(project_id=pid, name=data.name))
    db.commit()
    return serialize(row)


@app.get(Q + "/datasets/{id}/versions", response_model=Page[DatasetVersionView])
def dataset_versions(pid: str, id: str, db=D, key=A):
    ensure_project(db, key, Dataset, id, pid)
    return collection(db, DatasetVersion, DatasetVersion.dataset_id == id)


def save_version(db, key, pid, id, cases):
    ensure_project(db, key, Dataset, id, pid)
    db.scalar(select(Dataset).where(Dataset.id == id).with_for_update())
    ids = [c.id for c in cases]
    if len(ids) != len(set(ids)):
        raise HTTPException(422, "Duplicate case identifier")
    number = (db.scalar(select(func.max(DatasetVersion.number)).where(DatasetVersion.dataset_id == id)) or 0) + 1
    row = add(db, DatasetVersion(dataset_id=id, number=number, count=len(cases)))
    db.add_all([Case(version_id=row.id, case_id=c.id, data=c.model_dump(exclude_none=True)) for c in cases])
    db.commit()
    return serialize(row)


@app.post(Q + "/datasets/{id}/versions", status_code=201, response_model=DatasetVersionView)
def new_version(pid: str, id: str, data: DatasetCases, db=D, key=A):
    return save_version(db, key, pid, id, data.cases)


@app.post(Q + "/datasets/{id}/import", status_code=201, response_model=DatasetVersionView)
def import_cases(pid: str, id: str, data: ImportInput, db=D, key=A):
    ensure_project(db, key, Dataset, id, pid)
    try:
        cases = list(parse_records(data.format, data.content))
    except ImportFailure as exc:
        raise HTTPException(422, str(exc)) from None
    return save_version(db, key, pid, id, cases)


@app.post(Q + "/datasets/{id}/import-jobs", status_code=202, response_model=ImportJobView)
def create_import_job(pid: str, id: str, data: ImportInput, db=D, key=A):
    ensure_project(db, key, Dataset, id, pid)
    row = add(db, ImportJob(project_id=pid, dataset_id=id, format=data.format, content=data.content))
    db.commit()
    try:
        execute_import.delay(row.id)
    except Exception:
        log.warning("Import saved; queue recovery pending job=%s", row.id)
    return import_view(row)


def import_view(row):
    return {k: v for k, v in serialize(row).items() if k != "content"}


@app.get(Q + "/import-jobs/{id}", response_model=ImportJobView)
def import_status(pid: str, id: str, db=D, key=A):
    return import_view(ensure_project(db, key, ImportJob, id, pid))


@app.get(Q + "/datasets/{id}/import-jobs", response_model=ImportHistory)
def import_history(pid: str, id: str, db=D, key=A):
    ensure_project(db, key, Dataset, id, pid)
    return {
        "items": [
            import_view(row)
            for row in db.scalars(
                select(ImportJob).where(ImportJob.dataset_id == id).order_by(ImportJob.created_at.desc()).limit(50)
            )
        ]
    }


@app.get(Q + "/rubrics", response_model=Page[RubricVersionView])
def rubrics(pid: str, db=D, key=A):
    project(db, key, pid)
    return collection(db, RubricVersion, RubricVersion.project_id == pid)


@app.post(Q + "/rubrics", status_code=201, response_model=RubricVersionView)
def create_rubric(pid: str, data: RubricInput, db=D, key=A):
    project(db, key, pid)
    db.scalar(select(Project).where(Project.id == pid).with_for_update())
    number = (
        db.scalar(
            select(func.max(RubricVersion.number)).where(
                RubricVersion.project_id == pid, RubricVersion.name == data.name
            )
        )
        or 0
    ) + 1
    row = add(db, RubricVersion(project_id=pid, number=number, **data.model_dump()))
    db.commit()
    return serialize(row)


@app.get(Q + "/versions/{id}/stats")
def dataset_stats(pid: str, id: str, db=D, key=A):
    row = version(db, key, DatasetVersion, Dataset, id, "dataset_id", pid)
    items = list(db.scalars(select(Case).where(Case.version_id == id)))
    return {
        "count": row.count,
        "tags": dict(Counter(tag for c in items for tag in c.data.get("tags", []))),
        "with_reference": sum(bool(c.data.get("reference_answer") or c.data.get("expected_output")) for c in items),
    }


@app.post(Q + "/versions/{id}/cases", status_code=201, response_model=DatasetVersionView)
def append_case(pid: str, id: str, data: CaseInput, db=D, key=A):
    row = version(db, key, DatasetVersion, Dataset, id, "dataset_id", pid)
    cases = [CaseInput.model_validate(c.data) for c in db.scalars(select(Case).where(Case.version_id == id))]
    return save_version(db, key, pid, row.dataset_id, DatasetCases(cases=cases + [data]).cases)


@app.patch(Q + "/versions/{id}/cases/{case_id}", response_model=DatasetVersionView)
def edit_case(pid: str, id: str, case_id: str, data: CaseInput, db=D, key=A):
    row = version(db, key, DatasetVersion, Dataset, id, "dataset_id", pid)
    cases = [CaseInput.model_validate(c.data) for c in db.scalars(select(Case).where(Case.version_id == id))]
    if case_id not in {c.id for c in cases}:
        raise HTTPException(404, "Case not found")
    return save_version(db, key, pid, row.dataset_id, [data if c.id == case_id else c for c in cases])


@app.get(Q + "/versions/{id}/cases")
def cases(
    pid: str,
    id: str,
    q: str = "",
    tag: str = "",
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db=D,
    key=A,
):
    version(db, key, DatasetVersion, Dataset, id, "dataset_id", pid)
    rows = [c.data for c in db.scalars(select(Case).where(Case.version_id == id).order_by(Case.case_id))]
    filtered = [
        c for c in rows if (not q or q.casefold() in json.dumps(c).casefold()) and (not tag or tag in c.get("tags", []))
    ]
    return {"items": filtered[offset : offset + limit], "total": len(filtered), "offset": offset, "limit": limit}


@app.get(Q + "/versions/{id}/export")
def export_dataset(pid: str, id: str, db=D, key=A):
    version(db, key, DatasetVersion, Dataset, id, "dataset_id", pid)
    return {"items": [c.data for c in db.scalars(select(Case).where(Case.version_id == id).order_by(Case.case_id))]}


@app.get(Q + "/providers", response_model=Page[ScopedView])
def providers(pid: str, db=D, key=A):
    project(db, key, pid)
    return collection(db, Provider, Provider.project_id == pid)


@app.post(Q + "/providers", status_code=201)
def create_provider(pid: str, data: ProviderInput, db=D, key=A):
    project(db, key, pid)
    row = add(db, Provider(project_id=pid, name=data.name, settings=data.model_dump(exclude={"name"})))
    db.commit()
    return serialize(row)


@app.post(Q + "/providers/{id}/test")
def test_provider(pid: str, id: str, db=D, key=A):
    prov = ensure_project(db, key, Provider, id, pid)
    try:
        return generate(prov.settings, "Respond with OK", "OK", {"id": "connection", "reference_answer": "OK"})
    except Exception:
        raise HTTPException(502, "Provider request failed") from None


@app.get(Q + "/prompts", response_model=Page[ScopedView])
def prompts(pid: str, db=D, key=A):
    project(db, key, pid)
    return collection(db, Prompt, Prompt.project_id == pid)


@app.post(Q + "/prompts", status_code=201)
def create_prompt(pid: str, data: Name, db=D, key=A):
    project(db, key, pid)
    row = add(db, Prompt(project_id=pid, name=data.name))
    db.commit()
    return serialize(row)


@app.get(Q + "/prompts/{id}/versions", response_model=Page[PromptVersionView])
def prompt_versions(pid: str, id: str, db=D, key=A):
    ensure_project(db, key, Prompt, id, pid)
    return collection(db, PromptVersion, PromptVersion.prompt_id == id)


@app.post(Q + "/prompts/{id}/versions", status_code=201)
def add_prompt_version(pid: str, id: str, data: PromptInput, db=D, key=A):
    ensure_project(db, key, Prompt, id, pid)
    db.scalar(select(Prompt).where(Prompt.id == id).with_for_update())
    number = (db.scalar(select(func.max(PromptVersion.number)).where(PromptVersion.prompt_id == id)) or 0) + 1
    row = add(db, PromptVersion(prompt_id=id, number=number, **data.model_dump()))
    db.commit()
    return serialize(row)


@app.post(Q + "/prompt-versions/{id}/preview")
def preview_prompt(pid: str, id: str, variables: dict, db=D, key=A):
    row = version(db, key, PromptVersion, Prompt, id, "prompt_id", pid)
    try:
        return {"system": render(row.system, variables), "template": render(row.template, variables)}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@app.post(Q + "/prompt-versions/{id}/approve")
def approve_prompt(pid: str, id: str, db=D, key=A):
    pr = project(db, key, pid)
    member(db, key, pr.workspace_id, True)
    row = version(db, key, PromptVersion, Prompt, id, "prompt_id", pid)
    template = db.get(Prompt, row.prompt_id)
    template.approved_version_id = id
    audit(db, key, pr.workspace_id, "prompt.approved", id)
    db.commit()
    return serialize(template)


@app.get(Q + "/prompt-versions/{id}/diff")
def prompt_diff(pid: str, id: str, other: str, db=D, key=A):
    a = version(db, key, PromptVersion, Prompt, id, "prompt_id", pid)
    b = version(db, key, PromptVersion, Prompt, other, "prompt_id", pid)
    return {
        "system": list(difflib.unified_diff(a.system.splitlines(), b.system.splitlines())),
        "template": list(difflib.unified_diff(a.template.splitlines(), b.template.splitlines())),
    }


@app.get(P + "/metrics")
def metrics(key=A):
    return {"items": list(METRIC_REGISTRY.values())}


def summarize(db, run):
    config = db.get(Config, run.config_id)
    rows = list(db.scalars(select(Result).where(Result.run_id == run.id)))
    counts = Counter(r.status for r in rows)
    by_metric = defaultdict(list)
    for metric in db.scalars(select(MetricResult).join(Result).where(Result.run_id == run.id)):
        by_metric[metric.metric].append(metric.score)
    return {
        **serialize(run),
        "name": config.name,
        "config": serialize(config),
        "progress": {
            "success": counts["SUCCESS"],
            "failed": counts["ERROR"],
            "pending": counts["PENDING"],
            "skipped": counts["SKIPPED"],
        },
        "metrics": {m: aggregate(by_metric[m]) for m in config.settings["metrics"]},
    }


def schedule(run_id):
    try:
        execute.delay(run_id)
    except Exception:
        log.warning("Run saved; queue recovery pending run=%s", run_id)


@app.get(Q + "/overview")
def overview(pid: str, db=D, key=A):
    project(db, key, pid)
    counts = dict(db.execute(select(Run.status, func.count()).where(Run.project_id == pid).group_by(Run.status)).all())
    metrics = dict(
        db.execute(
            select(MetricResult.metric, func.avg(MetricResult.score))
            .join(Result)
            .join(Run)
            .where(Run.project_id == pid, MetricResult.metric.in_(["latency_ms"]))
            .group_by(MetricResult.metric)
        ).all()
    )
    estimated_cost = db.scalar(
        select(func.sum(MetricResult.score))
        .join(Result)
        .join(Run)
        .where(Run.project_id == pid, MetricResult.metric == "cost")
    )
    gates = list(db.scalars(select(Gate).where(Gate.project_id == pid).order_by(Gate.created_at.desc())))
    return {
        "run_count": sum(counts.values()),
        "completed": counts.get("COMPLETED", 0),
        "failed": counts.get("FAILED", 0) + counts.get("COMPLETED_WITH_ERRORS", 0),
        "average_latency_ms": metrics.get("latency_ms"),
        "estimated_cost": estimated_cost,
        "regression_count": len(gates),
        "gate_statuses": dict(Counter(g.report["status"] for g in gates)),
    }


@app.get(Q + "/runs", response_model=Page[RunView])
def runs(
    pid: str,
    status: str = "",
    q: str = "",
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db=D,
    key=A,
):
    project(db, key, pid)
    query = select(Run).join(Config).where(Run.project_id == pid)
    if status:
        query = query.where(Run.status == status)
    if q:
        query = query.where(Config.name.ilike("%" + q + "%"))
    rows = list(db.scalars(query.order_by(Run.created_at.desc()).offset(offset).limit(limit)))
    return {
        "items": [summarize(db, r) for r in rows],
        "offset": offset,
        "limit": limit,
        "total": db.scalar(select(func.count()).select_from(query.subquery())),
    }


@app.post(Q + "/runs", status_code=202, response_model=RunView)
def create_run(pid: str, data: RunInput, db=D, key=A):
    project(db, key, pid)
    dv = version(db, key, DatasetVersion, Dataset, data.dataset_version_id, "dataset_id", pid)
    pv = version(db, key, PromptVersion, Prompt, data.prompt_version_id, "prompt_id", pid)
    provider = ensure_project(db, key, Provider, data.provider_id, pid)
    if set(data.metrics) - set(METRICS) or len(set(data.metrics)) != len(data.metrics):
        raise HTTPException(422, "Unknown or duplicate metrics")
    judge_provider = (
        ensure_project(db, key, Provider, data.judge_provider_id, pid) if data.judge_provider_id else provider
    )
    if (
        provider.settings["kind"] != "fixture" or judge_provider.settings["kind"] != "fixture"
    ) and data.max_requests > live_request_limit():
        raise HTTPException(422, "Live request budget exceeds server limit")
    custom = {}
    if len(data.rubric_version_ids) != len(set(data.rubric_version_ids)):
        raise HTTPException(422, "Duplicate rubric versions")
    for rid in data.rubric_version_ids:
        rubric = ensure_project(db, key, RubricVersion, rid, pid)
        custom["rubric:" + rid] = {
            "id": rid,
            "name": rubric.name,
            "number": rubric.number,
            "criteria": rubric.criteria,
            "scoring_guidance": rubric.scoring_guidance,
        }
    if custom and judge_provider.settings["kind"] == "fixture":
        raise HTTPException(422, "Custom rubrics require a live judge provider")
    cases = list(db.scalars(select(Case).where(Case.version_id == dv.id)))
    for case in cases:
        values = {**case.data, "question": case.data["input"], "context": case.data.get("contexts", [])}
        try:
            render(pv.system, values)
            render(pv.template, values)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
    config = add(
        db,
        Config(
            project_id=pid,
            name=data.name,
            dataset_version_id=dv.id,
            prompt_version_id=pv.id,
            settings={
                **data.model_dump(exclude={"name", "dataset_version_id", "prompt_version_id"}),
                "provider": provider.settings,
                "judge_provider": judge_provider.settings,
                "rubrics": custom,
                "metrics": data.metrics + list(custom),
                "metric_version": VERSION,
            },
        ),
    )
    run = add(db, Run(project_id=pid, config_id=config.id, total=dv.count))
    db.add_all([Result(run_id=run.id, case_id=c.id) for c in cases])
    db.commit()
    schedule(run.id)
    return summarize(db, run)


@app.get(Q + "/runs/{id}", response_model=RunView)
def run_detail(pid: str, id: str, db=D, key=A):
    return summarize(db, ensure_project(db, key, Run, id, pid))


@app.patch(Q + "/runs/{id}")
def edit_notes(pid: str, id: str, data: Notes, db=D, key=A):
    run = ensure_project(db, key, Run, id, pid)
    run.notes = data.notes
    db.commit()
    return summarize(db, run)


@app.post(Q + "/runs/{id}/cancel")
def cancel(pid: str, id: str, db=D, key=A):
    ensure_project(db, key, Run, id, pid)
    run = db.scalar(select(Run).where(Run.id == id).with_for_update().execution_options(populate_existing=True))
    if run.status not in TERMINAL:
        run.status = "CANCEL_REQUESTED"
    db.commit()
    schedule(id)
    return summarize(db, run)


@app.post(Q + "/runs/{id}/retry", status_code=202)
def retry(pid: str, id: str, db=D, key=A):
    old = ensure_project(db, key, Run, id, pid)
    if old.status not in TERMINAL:
        raise HTTPException(409, "Run is active")
    run = add(db, Run(project_id=pid, config_id=old.config_id, total=old.total))
    prior = db.scalars(select(Result).where(Result.run_id == id))
    db.add_all([Result(run_id=run.id, case_id=r.case_id) for r in prior])
    db.commit()
    schedule(run.id)
    return summarize(db, run)


def result_rows(db, id):
    rows = []
    by_result = defaultdict(list)
    for metric in db.scalars(select(MetricResult).join(Result).where(Result.run_id == id)):
        by_result[metric.result_id].append(metric)
    for result, case in db.execute(
        select(Result, Case).join(Case, Case.id == Result.case_id).where(Result.run_id == id).order_by(Case.case_id)
    ):
        ms = by_result[result.id]
        rows.append(
            {
                **serialize(result),
                "case": case.data,
                "metrics": {m.metric: {"score": m.score, "version": m.version, "evidence": m.evidence} for m in ms},
            }
        )
    return rows


@app.get(Q + "/runs/{id}/results", response_model=Page[CaseResultView])
def results(
    pid: str,
    id: str,
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    status: str = "",
    db=D,
    key=A,
):
    ensure_project(db, key, Run, id, pid)
    rows = [r for r in result_rows(db, id) if not status or r["status"] == status]
    return {"items": rows[offset : offset + limit], "total": len(rows), "offset": offset, "limit": limit}


@app.get(Q + "/runs/{id}/export", response_model=ExportView)
def export_results(pid: str, id: str, db=D, key=A):
    run = ensure_project(db, key, Run, id, pid)
    return {"run": summarize(db, run), "items": result_rows(db, id)}


def compare_runs(db, a, b):
    left, right = summarize(db, a), summarize(db, b)
    ca, cb = left["config"], right["config"]
    if (
        ca["dataset_version_id"] != cb["dataset_version_id"]
        or ca["settings"]["metric_version"] != cb["settings"]["metric_version"]
        or ca["settings"]["k"] != cb["settings"]["k"]
    ):
        return {"compatible": False, "reason": "Dataset version, metric version or retrieval K differs"}
    ra = {r["case_id"]: r for r in result_rows(db, a.id)}
    rb = {r["case_id"]: r for r in result_rows(db, b.id)}
    pairs = []
    common = sorted(set(left["metrics"]) & set(right["metrics"]))
    for id in sorted(ra.keys() & rb.keys()):
        x, y = ra[id], rb[id]
        delta = {}
        for m in common:
            u = x["metrics"].get(m, {}).get("score")
            v = y["metrics"].get(m, {}).get("score")
            delta[m] = v - u if u is not None and v is not None else None
        pairs.append({"case": x["case"], "baseline": x, "candidate": y, "delta": delta})
    paired = {m: aggregate([p["delta"][m] for p in pairs]) for m in common}
    return {
        "compatible": True,
        "baseline": left,
        "candidate": right,
        "metrics": common,
        "pairs": pairs,
        "paired": paired,
    }


@app.get(Q + "/comparisons")
def compare(pid: str, baseline: str, candidate: str, db=D, key=A):
    a = ensure_project(db, key, Run, baseline, pid)
    b = ensure_project(db, key, Run, candidate, pid)
    return compare_runs(db, a, b)


@app.get(Q + "/baselines", response_model=Page[BaselineView])
def baselines(pid: str, db=D, key=A):
    project(db, key, pid)
    return collection(db, Baseline, Baseline.project_id == pid)


@app.post(Q + "/baselines", status_code=201)
def create_baseline(pid: str, data: BaselineInput, db=D, key=A):
    pr = project(db, key, pid)
    member(db, key, pr.workspace_id, True)
    run = ensure_project(db, key, Run, data.run_id, pid)
    if run.status != "COMPLETED":
        raise HTTPException(422, "Baseline must be a completed run")
    row = add(db, Baseline(project_id=pid, **data.model_dump()))
    audit(db, key, pr.workspace_id, "baseline.approved", row.id)
    db.commit()
    return serialize(row)


@app.get(Q + "/policies", response_model=Page[PolicyView])
def policies(pid: str, db=D, key=A):
    project(db, key, pid)
    return collection(db, Policy, Policy.project_id == pid)


@app.post(Q + "/policies", status_code=201)
def create_policy(pid: str, data: PolicyInput, db=D, key=A):
    project(db, key, pid)
    thresholds = data.model_dump(exclude={"name"}, exclude_none=True)
    if not thresholds:
        raise HTTPException(422, "At least one threshold required")
    row = add(db, Policy(project_id=pid, name=data.name, thresholds=thresholds))
    db.commit()
    return serialize(row)


@app.get(Q + "/regressions", response_model=Page[GateView])
def gates(pid: str, db=D, key=A):
    project(db, key, pid)
    return collection(db, Gate, Gate.project_id == pid)


@app.post(Q + "/regressions", status_code=201, response_model=GateView)
def gate(pid: str, data: GateInput, db=D, key=A):
    base = ensure_project(db, key, Baseline, data.baseline_id, pid)
    policy = ensure_project(db, key, Policy, data.policy_id, pid)
    candidate = ensure_project(db, key, Run, data.candidate_id, pid)
    baseline = db.get(Run, base.run_id)
    comparison = compare_runs(db, baseline, candidate)
    if not comparison["compatible"] or candidate.status != "COMPLETED":
        report = {"status": "INCONCLUSIVE", "checks": [], "reason": comparison.get("reason", "Candidate is incomplete")}
    else:
        required = {
            "minimum_exact_match": "exact_match",
            "maximum_quality_drop": "exact_match",
            "maximum_p95_latency_ms": "latency_ms",
            "maximum_estimated_cost_per_case": "cost",
            "minimum_json_schema_success_rate": "json_schema",
        }
        missing = [
            m
            for m in set(required[k] for k in policy.thresholds)
            if comparison["candidate"]["metrics"].get(m, {}).get("count", 0) != candidate.total
        ]
        if (
            "maximum_quality_drop" in policy.thresholds
            and comparison["paired"].get("exact_match", {}).get("count", 0) != candidate.total
        ):
            missing.append("paired exact_match")
        if missing:
            report = {
                "status": "INCONCLUSIVE",
                "checks": [],
                "reason": "Incomplete metric evidence",
                "missing": missing,
            }
        else:
            report = regression(
                comparison["baseline"]["metrics"], comparison["candidate"]["metrics"], policy.thresholds
            )
    if comparison["compatible"]:
        report["paired_changes"] = [
            {"case_id": pair["case"]["id"], "delta": pair["delta"]} for pair in comparison["pairs"]
        ]
    row = add(db, Gate(project_id=pid, **data.model_dump(), report=report))
    db.commit()
    return serialize(row)


def redact(value):
    if isinstance(value, dict):
        return {
            k: "[REDACTED]"
            if re.search(r"password|secret|token|api.?key|authorization", k, re.I) and k != "tokens"
            else redact(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [redact(v) for v in value]
    if isinstance(value, str):
        return re.sub(
            r"(?:Bearer\s+\S+|sk-[A-Za-z0-9_-]{8,}|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,})", "[REDACTED]", value, flags=re.I
        )
    return value


@app.get(Q + "/traces", response_model=Page[TraceView])
def traces(pid: str, kind: str = "", db=D, key=A):
    project(db, key, pid)
    filters = [Trace.project_id == pid]
    if kind:
        filters.append(Trace.kind == kind)
    return collection(db, Trace, *filters)


@app.post(Q + "/traces", status_code=201)
def trace(pid: str, body: TraceInput, db=D, key=A):
    project(db, key, pid)
    ids = {span.id for span in body.spans}
    parents = {span.id: span.parent_id for span in body.spans}
    if len(ids) != len(body.spans):
        raise HTTPException(422, "Duplicate span")
    for id in ids:
        seen = set()
        current = id
        while current:
            if current in seen or current not in ids:
                raise HTTPException(422, "Invalid span tree")
            seen.add(current)
            current = parents[current]
    data = redact(body.data)
    if body.kind == "rag":
        try:
            data = RagInput.model_validate(data).model_dump(mode="json", exclude_none=True)
        except ValidationError as exc:
            raise HTTPException(422, "Invalid RAG trace: " + str(exc)[:200]) from None
        case = {
            "contexts": data.get("contexts", data.get("retrieved_documents", [])),
            "expected_document_ids": data.get("expected_relevant_documents"),
            "expected_citations": data.get("expected_citations"),
            "reference_answer": data.get("reference_answer"),
        }
        response = {
            "content": data.get("answer"),
            "retrieved_document_ids": [
                d["id"] for d in sorted(data.get("retrieved_documents", []), key=lambda d: d.get("rank", 0))
            ],
            "citations": data.get("citations"),
        }
        data["evaluation"] = {
            m: {"score": v, "evidence": e}
            for m in ("recall_at_k", "mrr", "citation_precision", "citation_recall", "token_f1")
            for v, e in [score(m, case, response)]
        }
    if body.kind == "agent":
        actual = [{"name": s.name, "arguments": s.arguments} for s in body.spans if s.kind == "tool"]
        expected = data.get("expected_tool_calls")
        if expected is not None:
            try:
                value, evidence = score("tool_accuracy", {"expected_tool_calls": expected}, {"tool_calls": actual})
            except (TypeError, AttributeError, KeyError):
                raise HTTPException(422, "Invalid expected tool calls") from None
            data["evaluation"] = {"tool_accuracy": {"score": value, "evidence": evidence}}
        data["execution"] = {
            "failed_tools": sum(bool(s.error) for s in body.spans if s.kind == "tool"),
            "tokens": sum(s.tokens for s in body.spans),
            "duration_ms": max((s.duration_ms for s in body.spans), default=0),
            "retries": sum(s.retries for s in body.spans),
        }
    row = add(db, Trace(project_id=pid, name=body.name, kind=body.kind, data=data))
    db.add_all(
        [
            Span(
                trace_id=row.id,
                span_id=s.id,
                parent_id=s.parent_id,
                data=redact(s.model_dump(mode="json", exclude={"id", "parent_id", "response"}, exclude_none=True)),
            )
            for s in body.spans
        ]
    )
    db.commit()
    return serialize(row)


@app.get(Q + "/traces/{id}")
def trace_detail(pid: str, id: str, db=D, key=A):
    row = ensure_project(db, key, Trace, id, pid)
    spans = [serialize(s) for s in db.scalars(select(Span).where(Span.trace_id == id))]
    return {
        **serialize(row),
        "spans": spans,
        "tokens": sum(s["data"].get("tokens", 0) for s in spans),
        "errors": sum(bool(s["data"].get("error")) for s in spans),
    }
