"""Run against the real local evaluation API and its running worker."""

import json
import platform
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
            start = time.perf_counter()
            res = c.get(path + "/runs/" + run["id"])
            res.raise_for_status()
            api_s = time.perf_counter() - start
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
                    "self_comparison_seconds": comparison_s,
                    "average_trace_ingestion_seconds": trace_s,
                }
            )
    print(
        json.dumps(
            {
                "environment": platform.platform(),
                "results": results,
                "limitations": "Local fixture with synthetic inputs, API polling included; no paid provider requests.",
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    benchmark()
