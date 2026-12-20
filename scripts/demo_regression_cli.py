"""Verify CI exit codes against the seeded fixture runs through a real scoped key."""

import argparse
import json
import os
import subprocess
import sys
import httpx
from evalforge import EvalForgeClient

parser = argparse.ArgumentParser()
parser.add_argument(
    "--block", action="store_true", help="Return the failing CLI gate exit code"
)
args = parser.parse_args()

with httpx.Client(base_url="http://localhost:18090/api/v1", timeout=30) as c:
    response = c.post(
        "/auth/login",
        json={"email": "demo@evalforge.local", "password": "EvalForge-demo-local-2026"},
    )
    response.raise_for_status()
    c.headers["Authorization"] = "Bearer " + response.json()["token"]
    wid = c.get("/workspaces").json()["items"][0]["id"]
    pid = next(
        p["id"]
        for p in c.get(f"/workspaces/{wid}/projects").json()["items"]
        if p["name"] == "Evaluation lab"
    )
    prefix = f"/projects/{pid}"
    key = c.post(prefix + "/api-keys", json={"name": "temporary-cli-example"})
    key.raise_for_status()
    key = key.json()
    env = {**os.environ, "EVALFORGE_PROJECT_ID": pid, "EVALFORGE_API_KEY": key["token"]}
    try:
        baseline = c.get(prefix + "/baselines").json()["items"][0]
        policy = c.get(prefix + "/policies").json()["items"][0]
        runs = c.get(prefix + "/runs").json()["items"]
        economy = next(r for r in runs if r["name"] == "Economy fixture")
        with EvalForgeClient("http://localhost:18090", key["token"], pid) as sdk:
            assert sdk.datasets.list()
            assert sdk.evaluations.results(economy["id"])["items"]
        for candidate, expected in [(baseline["run_id"], 0), (economy["id"], 1)]:
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "evalforge.cli",
                    "--json",
                    "regression",
                    "check",
                    baseline["id"],
                    policy["id"],
                    candidate,
                ],
                env=env,
                check=False,
                capture_output=True,
                text=True,
            )
            report = json.loads(result.stdout)["report"]
            print(report["status"], "exit", result.returncode)
            assert result.returncode == expected
    finally:
        c.delete(prefix + "/api-keys/" + key["id"]).raise_for_status()

if args.block:
    sys.exit(1)
