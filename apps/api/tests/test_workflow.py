from uuid import uuid4
from fastapi.testclient import TestClient
from evalforge_api.main import app
from evalforge_api.worker import execute


def test_full_workflow(monkeypatch):
    monkeypatch.setattr(execute, "delay", lambda *args: None)
    client = TestClient(app)
    credentials = {"email": f"{uuid4()}@example.test", "password": "evaluation-test-password"}
    auth = client.post("/api/v1/auth/register", json=credentials).json()
    client.headers["Authorization"] = "Bearer " + auth["token"]
    wid = auth["workspace_id"]
    pid = client.get("/api/v1/workspaces/" + wid + "/projects").json()["items"][0]["id"]
    prefix = "/api/v1/projects/" + pid

    def post(path, data, status=201):
        response = client.post(prefix + path, json=data)
        assert response.status_code == status, response.text
        return response.json()

    def get(path):
        response = client.get(prefix + path)
        assert response.status_code == 200, response.text
        return response.json()

    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/ready").json()["status"] == "ready"
    dataset = post("/datasets", {"name": "workflow"})
    did = dataset["id"]
    version = post(
        "/datasets/" + did + "/import",
        {"format": "csv", "content": "id,input,reference_answer\ncase1,question,answer\ncase2,question,answer"},
    )
    vid = version["id"]
    assert get("/versions/" + vid + "/stats")["count"] == 2
    assert get("/versions/" + vid + "/cases?limit=1")["total"] == 2
    assert len(get("/versions/" + vid + "/cases?limit=1")["items"]) == 1
    post("/versions/" + vid + "/cases", {"id": "case3", "input": "new", "reference_answer": "third"})
    patched = client.patch(
        prefix + "/versions/" + vid + "/cases/case1", json={"id": "case1", "input": "q", "reference_answer": "new"}
    )
    assert patched.status_code == 200
    assert get("/versions/" + vid + "/export")["items"][0]["reference_answer"] == "answer"
    assert (
        client.post(prefix + "/datasets/" + did + "/import", json={"format": "jsonl", "content": "bad"}).status_code
        == 422
    )
    prompt = post("/prompts", {"name": "workflow"})
    prompt_path = "/prompts/" + prompt["id"] + "/versions"
    p1 = post(prompt_path, {"system": "Literal instructions", "template": "{{question}}"})
    p2 = post(prompt_path, {"system": "Revised instructions", "template": "{{question}}"})
    assert get("/prompt-versions/" + p1["id"] + "/diff?other=" + p2["id"])["system"]
    assert post("/prompt-versions/" + p1["id"] + "/preview", {"question": "test"}, 200)["template"] == "test"
    assert post("/prompt-versions/" + p1["id"] + "/approve", {}, 200)["approved_version_id"] == p1["id"]
    good = post("/providers", {"name": "precision", "kind": "fixture", "model": "fixture-precise"})
    bad = post("/providers", {"name": "economy", "kind": "fixture", "model": "fixture-economy"})
    assert post("/providers/" + good["id"] + "/test", {}, 200)["simulated"] is True
    config = {
        "name": "workflow",
        "dataset_version_id": vid,
        "prompt_version_id": p1["id"],
        "provider_id": good["id"],
        "metrics": ["exact_match", "cost", "latency_ms"],
        "max_requests": 10,
    }
    first = post("/runs", config, 202)
    execute.run(first["id"])
    second = post("/runs", {**config, "provider_id": bad["id"]}, 202)
    execute.run(second["id"])
    assert get("/runs/" + first["id"] + "/export")["run"]["status"] == "COMPLETED"
    comparison = get("/comparisons?baseline=" + first["id"] + "&candidate=" + second["id"])
    assert comparison["compatible"] and len(comparison["pairs"]) == 2
    overview = get("/overview")
    assert overview["run_count"] == 2 and overview["completed"] == 2
    baseline = post("/baselines", {"name": "approved", "run_id": first["id"]})
    policy = post("/policies", {"name": "budget", "maximum_estimated_cost_per_case": 1})
    report = post(
        "/regressions", {"baseline_id": baseline["id"], "policy_id": policy["id"], "candidate_id": second["id"]}
    )
    assert report["report"]["status"] == "PASS"
    policy = post("/policies", {"name": "schema", "minimum_json_schema_success_rate": 1})
    report = post(
        "/regressions", {"baseline_id": baseline["id"], "policy_id": policy["id"], "candidate_id": second["id"]}
    )
    assert report["report"]["status"] == "INCONCLUSIVE"
    note = client.patch(prefix + "/runs/" + first["id"], json={"notes": "tested"})
    assert note.json()["notes"] == "tested"
    replay = post("/runs/" + first["id"] + "/retry", {}, 202)
    assert replay["config_id"] == first["config_id"]
    rag = post(
        "/traces",
        {
            "name": "retrieval",
            "kind": "rag",
            "data": {
                "answer": "answer",
                "reference_answer": "answer",
                "retrieved_documents": [{"id": "a", "rank": 1}],
                "expected_relevant_documents": ["a"],
                "citations": ["a"],
                "expected_citations": ["a"],
            },
        },
    )
    assert rag["data"]["evaluation"]["recall_at_k"]["score"] == 1
    assert get("/traces/" + rag["id"])["tokens"] == 0
    agent = post(
        "/traces",
        {
            "name": "agent",
            "kind": "agent",
            "data": {"expected_tool_calls": [{"name": "lookup", "arguments": {"id": "1"}}]},
            "spans": [
                {
                    "id": "tool",
                    "name": "lookup",
                    "kind": "tool",
                    "started_at": "2026-01-01T00:00:00Z",
                    "ended_at": "2026-01-01T00:00:01Z",
                    "duration_ms": 1000,
                    "arguments": {"id": "1", "api_key": "secret"},
                }
            ],
        },
    )
    trace = get("/traces/" + agent["id"])
    assert trace["data"]["evaluation"]["tool_accuracy"]["score"] == 1
    assert trace["spans"][0]["data"]["arguments"]["api_key"] == "[REDACTED]"
    assert client.get("/api/v1/workspaces/" + wid + "/audit").json()["total"] >= 2
    assert client.post("/api/v1/auth/logout").status_code == 200
    assert client.get(prefix + "/datasets").status_code == 401
