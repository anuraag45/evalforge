import os
import logging
from concurrent.futures import ThreadPoolExecutor
from celery import Celery
from celery.signals import worker_process_init
from sqlalchemy import select, text
from .db import Session, engine, Run, Config, Result, Case, PromptVersion, MetricResult, now
from .metrics import score, VERSION, JUDGES
from .providers import generate, render, judge

log = logging.getLogger(__name__)
REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:16382/0")
app = Celery("evalforge", broker=REDIS_URL)
app.conf.update(
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_transport_options={"visibility_timeout": 3600},
    timezone="UTC",
    beat_schedule={"recover-active-runs": {"task": "evalforge.recover", "schedule": 30.0}},
    beat_schedule_filename="/tmp/evalforge-celerybeat",
)
TERMINAL = {"COMPLETED", "COMPLETED_WITH_ERRORS", "CANCELLED", "FAILED"}


@worker_process_init.connect
def reset_database_pool(**kwargs):
    engine.dispose(close=False)


@app.task(name="evalforge.recover")
def recover():
    with Session() as db:
        for rid in db.scalars(select(Run.id).where(Run.status.in_(["QUEUED", "RUNNING", "CANCEL_REQUESTED"]))):
            execute.delay(rid)


@app.task(name="evalforge.execute", bind=True)
def execute(self, run_id):
    with engine.connect() as connection:
        if not connection.scalar(text("SELECT pg_try_advisory_lock(hashtextextended(:id, 0))"), {"id": run_id}):
            return
        try:
            _execute(run_id, self.request.id)
        finally:
            connection.execute(text("SELECT pg_advisory_unlock(hashtextextended(:id, 0))"), {"id": run_id})


def _evaluate(run_id, result_id, case, system, template, settings):
    provider = settings["provider"]
    try:
        values = {**case, "question": case["input"], "context": case.get("contexts", [])}
        response = generate(provider, render(system, values), render(template, values), case)
        metrics = []
        judge_cost = 0.0
        unknown_cost = False
        for name in settings["metrics"]:
            if name in JUDGES:
                value, evidence = judge(name, case, response, provider)
                if evidence.get("cost") is None and provider["kind"] != "fixture":
                    unknown_cost = True
                else:
                    judge_cost += evidence.get("cost") or 0
            else:
                value, evidence = score(name, case, response, settings["k"])
            metrics.append(
                MetricResult(result_id=result_id, metric=name, version=VERSION, score=value, evidence=evidence)
            )
        response["total_evaluation_cost"] = (
            None if unknown_cost or response.get("cost") is None else response["cost"] + judge_cost
        )
        with Session.begin() as db:
            result = db.get(Result, result_id)
            result.status, result.response, result.error = "SUCCESS", response, None
            db.add_all(metrics)
    except Exception:
        log.warning("Evaluation case failed run=%s result=%s", run_id, result_id)
        with Session.begin() as db:
            result = db.get(Result, result_id)
            result.status, result.error = (
                "ERROR",
                "Generation or evaluation failed. Check provider configuration and case input.",
            )


def _execute(run_id, job_id):
    log.info("run=%s job=%s", run_id, job_id)
    while True:
        with Session.begin() as db:
            run = db.scalar(select(Run).where(Run.id == run_id).with_for_update())
            if not run or run.status in TERMINAL:
                return
            if run.status == "CANCEL_REQUESTED":
                run.status, run.finished_at = "CANCELLED", now()
                return
            config = db.get(Config, run.config_id)
            settings = config.settings
            provider = settings["provider"]
            concurrency = min(settings["concurrency"], provider.get("concurrency", 16))
            if settings.get("max_cost") is not None:
                concurrency = 1
            pending = list(
                db.scalars(
                    select(Result)
                    .where(Result.run_id == run_id, Result.status == "PENDING")
                    .order_by(Result.id)
                    .limit(concurrency)
                )
            )
            if not pending:
                errors = db.scalar(select(Result.id).where(Result.run_id == run_id, Result.status == "ERROR").limit(1))
                run.status = "COMPLETED_WITH_ERRORS" if errors else "COMPLETED"
                run.finished_at = now()
                return
            results = list(
                db.scalars(select(Result).where(Result.run_id == run_id, Result.status.in_(["SUCCESS", "ERROR"])))
            )
            cost_values = [
                (r.response or {}).get("total_evaluation_cost", (r.response or {}).get("cost")) for r in results
            ]
            cost = sum(v for v in cost_values if v is not None)
            reservation = (provider["retries"] + 1) * (
                1 + 2 * sum(m in JUDGES for m in settings["metrics"] if provider["kind"] != "fixture")
            )
            remaining = (settings["max_requests"] - run.requests) // reservation
            if remaining <= 0 or (
                settings.get("max_cost") is not None
                and (cost >= settings["max_cost"] or any(v is None for v in cost_values))
            ):
                run.status, run.error, run.finished_at = (
                    "COMPLETED_WITH_ERRORS",
                    "Request or cost budget exhausted or cost unavailable",
                    now(),
                )
                return
            pending = pending[:remaining]
            run.status = "RUNNING"
            run.requests += reservation * len(pending)
            prompt = db.get(PromptVersion, config.prompt_version_id)
            system, template = prompt.system, prompt.template
            batch = []
            for result in pending:
                result.attempts += 1
                batch.append((result.id, db.get(Case, result.case_id).data))
        if len(batch) == 1:
            result_id, case = batch[0]
            _evaluate(run_id, result_id, case, system, template, settings)
        else:
            with ThreadPoolExecutor(max_workers=len(batch)) as executor:
                futures = [
                    executor.submit(_evaluate, run_id, result_id, case, system, template, settings)
                    for result_id, case in batch
                ]
                for future in futures:
                    future.result()
