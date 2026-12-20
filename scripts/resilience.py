"""Controlled fault injection against the local EvalForge Compose project.
Uses separate synthetic data and restores the affected services in finally.
"""

import argparse
import json
import subprocess
import time
from pathlib import Path
from uuid import uuid4
import httpx

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://localhost:18090/api/v1"


def compose(*args):
    result = subprocess.run(
        ["docker", "compose", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=80,
    )
    if result.returncode:
        raise RuntimeError("Compose operation failed: " + " ".join(args))


def main(graceful_only=False):
    results = []
    with httpx.Client(base_url=BASE, timeout=15) as client:

        def post(path, body):
            r = client.post(path, json=body)
            r.raise_for_status()
            return r.json()

        auth = post(
            "/auth/register",
            {
                "email": f"fault-{uuid4()}@example.test",
                "password": "local-fault-test-password",
            },
        )
        client.headers["Authorization"] = "Bearer " + auth["token"]
        project = client.get(
            "/workspaces/" + auth["workspace_id"] + "/projects"
        ).json()["items"][0]["id"]
        prefix = "/projects/" + project
        dataset = post(prefix + "/datasets", {"name": "Fault injection fixture"})
        count = 450
        dv = post(
            prefix + "/datasets/" + dataset["id"] + "/versions",
            {
                "cases": [
                    {
                        "id": str(i),
                        "input": "What is the return window?",
                        "reference_answer": "30 days",
                    }
                    for i in range(count)
                ]
            },
        )
        p = post(prefix + "/prompts", {"name": "Fault injection prompt"})
        pv = post(
            prefix + "/prompts/" + p["id"] + "/versions", {"template": "{{question}}"}
        )
        provider = post(
            prefix + "/providers",
            {"name": "Offline fixture", "kind": "fixture", "model": "fixture-precise"},
        )

        def create(name, budget=1000):
            return post(
                prefix + "/runs",
                {
                    "name": name,
                    "dataset_version_id": dv["id"],
                    "prompt_version_id": pv["id"],
                    "provider_id": provider["id"],
                    "metrics": ["exact_match"],
                    "max_requests": budget,
                    "concurrency": 1,
                },
            )["id"]

        def wait(id, predicate, timeout=100):
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                try:
                    r = client.get(prefix + "/runs/" + id)
                    if r.status_code == 200 and predicate(r.json()):
                        return r.json()
                except httpx.HTTPError:
                    pass
                time.sleep(0.1)
            raise TimeoutError("Run " + id + " did not reach requested state")

        def running(id):
            return wait(
                id, lambda x: x["status"] == "RUNNING" and x["progress"]["success"] > 0
            )

        def verify(name, id, expected):
            run = wait(
                id,
                lambda x: x["status"]
                in ["COMPLETED", "COMPLETED_WITH_ERRORS", "CANCELLED", "FAILED"],
            )
            exported = client.get(prefix + "/runs/" + id + "/export").json()
            items = exported["items"]
            assert len(items) == count and len({x["case_id"] for x in items}) == count
            assert run["status"] == expected, (name, run["status"], run["error"])
            assert run["metrics"]["exact_match"]["count"] == run["progress"]["success"]
            if expected == "COMPLETED":
                assert run["progress"]["success"] == count
            if expected == "CANCELLED":
                assert run["progress"]["skipped"] > 0
            result = {
                "scenario": name,
                "status": run["status"],
                "progress": run["progress"],
                "requests_reserved": run["requests"],
                "unique_cases": len(items),
                "error": run["error"],
            }
            results.append(result)
            print(json.dumps(result), flush=True)

        if graceful_only:
            id = create("graceful shutdown")
            before = running(id)
            try:
                compose("stop", "--timeout", "90", "worker")
            finally:
                compose("start", "worker")
            verify("graceful worker shutdown", id, "COMPLETED")
            results[-1]["completed_before_shutdown"] = before["progress"]["success"]
            target = ROOT / "docs/resilience-results.json"
            previous = (
                json.loads(target.read_text(encoding="utf-8"))
                if target.exists()
                else []
            )
            target.write_text(
                json.dumps(previous + results, indent=2), encoding="utf-8"
            )
            return
        scenarios = [
            ("worker termination/restart", "worker", "kill"),
            ("Redis interruption", "redis", "stop"),
            ("PostgreSQL interruption", "db", "stop"),
        ]
        for name, service, method in scenarios:
            id = create(name)
            started = running(id)
            try:
                if method == "kill":
                    compose("kill", "--signal", "SIGKILL", service)
                else:
                    compose("stop", "--timeout", "1", service)
                time.sleep(2)
            finally:
                compose("start", service)
            verify(name, id, "COMPLETED")
            results[-1]["completed_before_fault"] = started["progress"]["success"]
        id = create("duplicate delivery")
        running(id)
        compose(
            "exec",
            "-T",
            "worker",
            "python",
            "-c",
            f"from evalforge_api.worker import execute; execute.delay('{id}'); execute.delay('{id}')",
        )
        verify("duplicate task delivery", id, "COMPLETED")
        id = create("cancellation")
        running(id)
        post(prefix + "/runs/" + id + "/cancel", {})
        verify("cancel during execution", id, "CANCELLED")
        id = create("budget", 10)
        verify("request budget exhaustion", id, "COMPLETED_WITH_ERRORS")
    (ROOT / "docs/resilience-results.json").write_text(
        json.dumps(results, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--graceful-only", action="store_true")
    main(parser.parse_args().graceful_only)
