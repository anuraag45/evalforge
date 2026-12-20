"""Run against the real local evaluation API and its running worker."""

import json
import platform
import math
import statistics
from sqlalchemy import create_engine, text
import os
import time
from uuid import uuid4
import httpx


def benchmark():
    results = []
    with httpx.Client(base_url="http://localhost:18090/api/v1", timeout=180) as c:
        auth = c.post(
            "/auth/register",
            json={
                "email": f"perf-{uuid4()}@example.test",
                "password": "benchmark-local-only",
            },
        )
        auth.raise_for_status()
        auth = auth.json()
        c.headers["Authorization"] = "Bearer " + auth["token"]
        pid = c.get("/workspaces/" + auth["workspace_id"] + "/projects").json()[
            "items"
        ][0]["id"]
        path = "/projects/" + pid

        def post(p, body):
            r = c.post(path + p, json=body)
            r.raise_for_status()
            return r.json()

        prompt = post("/prompts", {"name": "benchmark"})
        pv = post(
            "/prompts/" + prompt["id"] + "/versions",
            {"template": "{{question}}", "system": ""},
        )
        provider = post(
            "/providers",
            {
                "name": "fixture",
                "kind": "fixture",
                "model": "fixture-precise",
                "concurrency": 4,
            },
        )

        def percentiles(values):
            ordered = sorted(values)
            return {
                "p50": statistics.median(ordered),
                "p95": ordered[math.ceil(0.95 * len(ordered)) - 1],
                "p99": ordered[math.ceil(0.99 * len(ordered)) - 1],
            }

        for count, concurrency in ((100, 1), (100, 4), (1000, 4)):
            dataset = post("/datasets", {"name": f"benchmark-{count}"})
            payload = "\n".join(
                json.dumps(
                    {
                        "id": str(i),
                        "input": "What is the refund policy?",
                        "reference_answer": "30 days",
                    }
                )
                for i in range(count)
            )
            start = time.perf_counter()
            version = post(
                "/datasets/" + dataset["id"] + "/import",
                {"format": "jsonl", "content": payload},
            )
            import_s = time.perf_counter() - start
            body = {
                "name": f"benchmark-{count}-{concurrency}",
                "dataset_version_id": version["id"],
                "prompt_version_id": pv["id"],
                "provider_id": provider["id"],
                "metrics": ["exact_match", "token_f1", "latency_ms", "cost"],
                "max_requests": count,
                "concurrency": concurrency,
            }
            start = time.perf_counter()
            run = post("/runs", body)
            while True:
                status = c.get(path + "/runs/" + run["id"])
                status.raise_for_status()
                if status.json()["status"] not in (
                    "QUEUED",
                    "RUNNING",
                    "CANCEL_REQUESTED",
                ):
                    break
                if time.perf_counter() - start > 180:
                    raise TimeoutError(run["id"])
                time.sleep(0.25)
            elapsed = time.perf_counter() - start
            assert status.json()["status"] == "COMPLETED", status.text
            samples = []
            for _ in range(20):
                start = time.perf_counter()
                res = c.get(path + "/runs/" + run["id"])
                res.raise_for_status()
                samples.append((time.perf_counter() - start) * 1000)
            api_s = statistics.median(samples) / 1000
            start = time.perf_counter()
            res = c.get(
                path + "/comparisons",
                params={"baseline": run["id"], "candidate": run["id"]},
            )
            res.raise_for_status()
            comparison_s = time.perf_counter() - start
            start = time.perf_counter()
            for i in range(10):
                post(
                    "/traces",
                    {
                        "name": "benchmark",
                        "kind": "agent",
                        "data": {"task": "fixture"},
                        "spans": [],
                    },
                )
            trace_s = (time.perf_counter() - start) / 10
            results.append(
                {
                    "cases": count,
                    "concurrency": concurrency,
                    "import_seconds": import_s,
                    "execution_seconds": elapsed,
                    "cases_per_second": count / elapsed,
                    "run_summary_seconds": api_s,
                    "api_summary_ms_percentiles": percentiles(samples),
                    "self_comparison_seconds": comparison_s,
                    "average_trace_ingestion_seconds": trace_s,
                }
            )
        # Two simultaneously queued runs over the last dataset.
        start = time.perf_counter()
        concurrent = [
            post("/runs", {**body, "name": "parallel-" + str(i)})["id"]
            for i in range(2)
        ]
        while True:
            states = [c.get(path + "/runs/" + rid).json() for rid in concurrent]
            if all(x["status"] == "COMPLETED" for x in states):
                break
            if time.perf_counter() - start > 180:
                raise TimeoutError("Parallel runs")
            time.sleep(0.25)
        elapsed = time.perf_counter() - start
        parallel = {
            "runs": 2,
            "cases": 2 * count,
            "seconds": elapsed,
            "cases_per_second": 2 * count / elapsed,
        }
        engine = create_engine(
            os.getenv(
                "DATABASE_URL",
                "postgresql+psycopg://evalforge:evalforge-local-dev@127.0.0.1:15452/evalforge",
            )
        )
        with engine.connect() as db:
            started = time.perf_counter()
            plan = db.execute(
                text(
                    "EXPLAIN (ANALYZE, FORMAT JSON) SELECT status,count(*) FROM case_results WHERE run_id=:id GROUP BY status"
                ),
                {"id": concurrent[0]},
            ).scalar()
            db_query = {
                "execution_ms": plan[0]["Execution Time"],
                "planning_ms": plan[0]["Planning Time"],
                "client_ms": (time.perf_counter() - started) * 1000,
            }
        engine.dispose()
    print(
        json.dumps(
            {
                "environment": platform.platform(),
                "results": results,
                "parallel_runs": parallel,
                "database_group_by": db_query,
                "limitations": "Local fixture with synthetic inputs, API polling included; no paid provider requests.",
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    benchmark()
