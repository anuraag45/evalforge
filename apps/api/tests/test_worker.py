from uuid import uuid4
from fastapi.testclient import TestClient
from evalforge_api.main import app
from evalforge_api.worker import execute


def test_worker_durable_idempotent_budget_cancel(monkeypatch):
    # Dispatch is controlled here; execute the actual Celery task against PostgreSQL.
    monkeypatch.setattr(execute, "delay", lambda *args: None)
    c = TestClient(app)
    auth = c.post(
        "/api/v1/auth/register", json={"email": f"{uuid4()}@example.test", "password": "secure-test-password"}
    ).json()
    c.headers["Authorization"] = "Bearer " + auth["token"]
    p = c.get("/api/v1/workspaces/" + auth["workspace_id"] + "/projects").json()["items"][0]["id"]
    path = "/api/v1/projects/" + p

    def post(endpoint, data):
        res = c.post(path + endpoint, json=data)
        assert res.status_code < 300, res.text
        return res.json()

    dataset = post("/datasets", {"name": "worker fixture"})
    version = post(
        "/datasets/" + dataset["id"] + "/versions",
        {"cases": [{"id": str(i), "input": "q", "reference_answer": "a"} for i in range(8)]},
    )
    prompt = post("/prompts", {"name": "p"})
    pv = post("/prompts/" + prompt["id"] + "/versions", {"system": "", "template": "{{question}}"})
    prov = post("/providers", {"name": "model", "kind": "fixture", "model": "fixture-precise"})
    config = {
        "name": "run",
        "dataset_version_id": version["id"],
        "prompt_version_id": pv["id"],
        "provider_id": prov["id"],
        "metrics": ["exact_match", "cost"],
        "max_requests": 8,
        "concurrency": 4,
    }
    run = post("/runs", config)
    execute.run(run["id"])
    execute.run(run["id"])
    result = c.get(path + "/runs/" + run["id"]).json()
    assert result["status"] == "COMPLETED"
    assert result["requests"] == 8
    assert result["progress"]["success"] == 8
    assert result["metrics"]["exact_match"]["count"] == 8
    limited = post("/runs", {**config, "max_requests": 2})
    execute.run(limited["id"])
    limited_status = c.get(path + "/runs/" + limited["id"]).json()
    assert limited_status["status"] == "COMPLETED_WITH_ERRORS"
    assert limited_status["progress"]["success"] == 2
    cancel = post("/runs", config)
    post("/runs/" + cancel["id"] + "/cancel", {})
    execute.run(cancel["id"])
    assert c.get(path + "/runs/" + cancel["id"]).json()["status"] == "CANCELLED"
    assert c.get(path + "/runs/" + cancel["id"]).json()["progress"]["success"] == 0
