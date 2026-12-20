"""Time persisted JSONL import job from acceptance through publication."""

import json
import time
from uuid import uuid4
from pathlib import Path
import httpx

with httpx.Client(base_url="http://localhost:18090/api/v1", timeout=30) as c:
    a = c.post(
        "/auth/register",
        json={
            "email": f"import-{uuid4()}@example.test",
            "password": "benchmark-local-only",
        },
    )
    a.raise_for_status()
    a = a.json()
    c.headers["Authorization"] = "Bearer " + a["token"]
    pid = c.get("/workspaces/" + a["workspace_id"] + "/projects").json()["items"][0][
        "id"
    ]
    path = "/projects/" + pid
    d = c.post(path + "/datasets", json={"name": "Async import benchmark"})
    d.raise_for_status()
    dataset = d.json()
    content = "\n".join(
        json.dumps({"id": str(i), "input": "question", "reference_answer": "answer"})
        for i in range(1000)
    )
    start = time.perf_counter()
    r = c.post(
        path + "/datasets/" + dataset["id"] + "/import-jobs",
        json={"format": "jsonl", "content": content},
    )
    r.raise_for_status()
    accepted = time.perf_counter() - start
    job = r.json()
    observations = []
    while job["status"] not in ("COMPLETED", "FAILED"):
        time.sleep(0.05)
        status = c.get(path + "/import-jobs/" + job["id"])
        status.raise_for_status()
        job = status.json()
        observations.append(job["processed"])
        if time.perf_counter() - start > 60:
            raise TimeoutError("Import job")
    duration = time.perf_counter() - start
    assert job["status"] == "COMPLETED" and job["processed"] == 1000
    report = {
        "cases": 1000,
        "accept_seconds": accepted,
        "publish_seconds": duration,
        "observed_progress_counts": observations,
        "final_status": job["status"],
    }
    target = Path(__file__).resolve().parents[1] / "docs/benchmark-import-job.json"
    target.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
