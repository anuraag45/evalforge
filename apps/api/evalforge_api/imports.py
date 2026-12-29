"""Validate import records without exposing raw input in error messages."""

import csv
import io
import json
from .schemas import CaseInput

JSON_FIELDS = {
    "contexts",
    "expected_document_ids",
    "retrieved_document_ids",
    "expected_citations",
    "expected_tool_calls",
    "tags",
    "metadata",
    "json_schema",
}


class ImportFailure(ValueError):
    pass


def _reject_constant(name):
    # json.loads accepts NaN/Infinity, which PostgreSQL json columns reject at insert time.
    raise ValueError("Non-finite number " + name)


def strict_json(value):
    return json.loads(value, parse_constant=_reject_constant)


def raw_records(format, content):
    try:
        if format == "jsonl":
            yield from ((i, line) for i, line in enumerate(content.splitlines(), 1) if line.strip())
        else:
            reader = csv.DictReader(io.StringIO(content), strict=True)
            fields = reader.fieldnames or []
            if len(fields) != len(set(fields)) or not {"id", "input"}.issubset(fields):
                raise ImportFailure("CSV requires unique headers including id and input")
            yield from enumerate(reader, 2)
    except csv.Error:
        raise ImportFailure("Malformed CSV or field exceeds parser limit") from None


def parse_records(format, content):
    seen = set()
    for line, raw in raw_records(format, content):
        try:
            if format == "jsonl":
                row = strict_json(raw)
            else:
                row = {k: v for k, v in raw.items() if v not in (None, "")}
                for key in JSON_FIELDS & row.keys():
                    row[key] = strict_json(row[key])
            case = CaseInput.model_validate(row)
        except (ValueError, TypeError, KeyError):
            raise ImportFailure(f"Invalid case at row {line}: check required fields and JSON values") from None
        if case.id in seen:
            raise ImportFailure(f"Duplicate case identifier at row {line}")
        seen.add(case.id)
        if len(seen) > 10000:
            raise ImportFailure("Import exceeds 10,000 cases")
        yield case
    if not seen:
        raise ImportFailure("Import contains no cases")


def process_import(job_id):
    from sqlalchemy import select, func, text
    from sqlalchemy.exc import OperationalError
    from .db import engine, Session, ImportJob, Dataset, DatasetVersion, Case, now

    with engine.connect() as lock:
        if not lock.scalar(text("SELECT pg_try_advisory_lock(hashtextextended(:id, 1))"), {"id": job_id}):
            return
        try:
            with Session.begin() as db:
                job = db.get(ImportJob, job_id)
                if not job or job.status in ("COMPLETED", "FAILED"):
                    return
                job.status = "RUNNING"
                content, format, dataset_id = job.content, job.format, job.dataset_id
            cases = []
            try:
                total = sum(1 for _ in raw_records(format, content))
                with Session.begin() as db:
                    job = db.scalar(select(ImportJob).where(ImportJob.id == job_id).with_for_update())
                    if job.status in ("COMPLETED", "FAILED"):
                        return
                    job.total = total
                for case in parse_records(format, content):
                    cases.append(case)
                    if len(cases) % 50 == 0:
                        with Session.begin() as db:
                            job = db.scalar(select(ImportJob).where(ImportJob.id == job_id).with_for_update())
                            if job.status in ("COMPLETED", "FAILED"):
                                return
                            job.processed = max(job.processed, len(cases))
            except ImportFailure as exc:
                with Session.begin() as db:
                    job = db.scalar(select(ImportJob).where(ImportJob.id == job_id).with_for_update())
                    if job.status in ("COMPLETED", "FAILED"):
                        return
                    job.status = "FAILED"
                    job.error = str(exc)
                    job.content = None
                    job.processed = max(job.processed, len(cases))
                    job.finished_at = now()
                return
            with Session.begin() as db:
                job = db.scalar(select(ImportJob).where(ImportJob.id == job_id).with_for_update())
                if job.status in ("COMPLETED", "FAILED"):
                    return
                db.scalar(select(Dataset).where(Dataset.id == dataset_id).with_for_update())
                number = (
                    db.scalar(select(func.max(DatasetVersion.number)).where(DatasetVersion.dataset_id == dataset_id))
                    or 0
                ) + 1
                version = DatasetVersion(dataset_id=dataset_id, number=number, count=len(cases))
                db.add(version)
                db.flush()
                db.add_all(
                    [Case(version_id=version.id, case_id=c.id, data=c.model_dump(exclude_none=True)) for c in cases]
                )
                job.version_id = version.id
                job.processed = len(cases)
                job.total = len(cases)
                job.status = "COMPLETED"
                job.content = None
                job.finished_at = now()
        finally:
            try:
                lock.execute(text("SELECT pg_advisory_unlock(hashtextextended(:id, 1))"), {"id": job_id})
            except OperationalError:
                pass
