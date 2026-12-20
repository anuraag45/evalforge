from uuid import uuid4
import json
import httpx
import pytest
from fastapi.testclient import TestClient
from evalforge_api.main import app
from evalforge_api.worker import execute, execute_import
from evalforge_api.providers import generate, ProviderError
from evalforge_api.metrics import score, aggregate
from evalforge_api.configuration import validate_environment, registration_allowed, reserved_demo_email


def provider(**kw):
    return {
        "kind": "gemini",
        "model": "gemini-3.5-flash-lite",
        "temperature": 0,
        "max_tokens": 64,
        "timeout": 1,
        "retries": 0,
        "input_price": 0,
        "output_price": 0,
        **kw,
    }


def test_gemini_and_provider_errors(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    calls = []

    def fake(url, **kwargs):
        calls.append(kwargs)
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "candidates": [{"content": {"parts": [{"text": "OK"}]}, "finishReason": "STOP"}],
                "usageMetadata": {"promptTokenCount": 3, "candidatesTokenCount": 1},
            },
        )

    monkeypatch.setattr(httpx, "post", fake)
    r = generate(provider(), "", "ok", {"id": "1"})
    assert r["content"] == "OK" and r["tokens"] == 4 and not r.get("simulated", False)
    assert calls[0]["headers"]["x-goog-api-key"] == "test-only"

    def timeout(url, **kwargs):
        raise httpx.ReadTimeout("simulated")

    monkeypatch.setattr(httpx, "post", timeout)
    with pytest.raises(ProviderError, match="timeout"):
        generate(provider(), "", "ok", {"id": "1"})
    attempts = []

    def throttled(url, **kwargs):
        attempts.append(1)
        return httpx.Response(429, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", throttled)
    with pytest.raises(ProviderError, match="429"):
        generate(provider(retries=1), "", "ok", {"id": "1"})
    assert len(attempts) == 2
    monkeypatch.setattr(
        httpx, "post", lambda url, **kwargs: httpx.Response(200, request=httpx.Request("POST", url), text="not JSON")
    )
    with pytest.raises(ProviderError, match="malformed JSON"):
        generate(provider(), "", "ok", {"id": "1"})
    monkeypatch.setattr(
        httpx,
        "post",
        lambda url, **kwargs: httpx.Response(200, request=httpx.Request("POST", url), json={"candidates": []}),
    )
    with pytest.raises(ProviderError, match="no usable candidate"):
        generate(provider(), "", "ok", {"id": "1"})


def test_unavailable_metrics_and_environment(monkeypatch):
    assert score("json_schema", {"json_schema": {"type": "object"}}, {})[0] is None
    assert aggregate([None])["mean"] is None
    monkeypatch.setenv("EVALFORGE_ENV", "production")
    monkeypatch.delenv("EVALFORGE_ALLOW_REGISTRATION", raising=False)
    assert not registration_allowed()
    assert reserved_demo_email("demo@evalforge.local")
    monkeypatch.setenv("EVALFORGE_ALLOW_REGISTRATION", "true")
    assert registration_allowed()
    monkeypatch.setenv("DATABASE_URL", "postgresql://x:evalforge-local-dev@db/x")
    with pytest.raises(RuntimeError, match="non-demo"):
        validate_environment()


def test_versioned_rubrics_imports_and_snapshots(monkeypatch):
    monkeypatch.setattr(execute, "delay", lambda *args: None)
    monkeypatch.setattr(execute_import, "delay", lambda *args: None)
    monkeypatch.setenv("GEMINI_API_KEY", "test-only")

    def fake(url, **kwargs):
        body = {"score": 0.75, "evidence": "context", "explanation": "partly complete"}
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "candidates": [{"content": {"parts": [{"text": json.dumps(body)}]}}],
                "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 10},
            },
        )

    monkeypatch.setattr(httpx, "post", fake)
    c = TestClient(app)
    auth = c.post(
        "/api/v1/auth/register", json={"email": f"{uuid4()}@example.test", "password": "secure-test-password"}
    ).json()
    c.headers["Authorization"] = "Bearer " + auth["token"]
    pid = c.get("/api/v1/workspaces/" + auth["workspace_id"] + "/projects").json()["items"][0]["id"]
    path = "/api/v1/projects/" + pid

    def post(endpoint, data):
        r = c.post(path + endpoint, json=data)
        assert r.status_code < 300, r.text
        return r.json()

    def get(endpoint):
        r = c.get(path + endpoint)
        assert r.status_code == 200, r.text
        return r.json()

    d = post("/datasets", {"name": "import"})
    content = "\n".join(json.dumps({"id": str(i), "input": "q", "reference_answer": "a"}) for i in range(61))
    job = post("/datasets/" + d["id"] + "/import-jobs", {"format": "jsonl", "content": content})
    assert job["status"] == "QUEUED" and "content" not in job
    execute_import.run(job["id"])
    execute_import.run(job["id"])
    done = get("/import-jobs/" + job["id"])
    assert done["status"] == "COMPLETED" and done["processed"] == 61
    assert get("/datasets/" + d["id"] + "/versions")["total"] == 1
    bad = post("/datasets/" + d["id"] + "/import-jobs", {"format": "jsonl", "content": content + "\n{}"})
    execute_import.run(bad["id"])
    assert get("/import-jobs/" + bad["id"])["status"] == "FAILED"
    assert get("/import-jobs/" + bad["id"])["processed"] == 61
    assert get("/datasets/" + d["id"] + "/versions")["total"] == 1
    r1 = post(
        "/rubrics",
        {"name": "Accuracy", "criteria": "Check factual accuracy", "scoring_guidance": "Use zero to one scores"},
    )
    r2 = post(
        "/rubrics",
        {
            "name": "Accuracy",
            "criteria": "Check accuracy and completeness",
            "scoring_guidance": "Use zero to one scores",
        },
    )
    assert r1["number"] == 1 and r2["number"] == 2
    p = post("/prompts", {"name": "prompt"})
    pv = post("/prompts/" + p["id"] + "/versions", {"template": "{{question}}"})
    gen = post("/providers", {"name": "fixture", "kind": "fixture", "model": "fixture-precise"})
    j = post("/providers", {"name": "judge", "kind": "gemini", "model": "gemini-3.5-flash-lite"})
    version = post(
        "/datasets/" + d["id"] + "/versions", {"cases": [{"id": "case", "input": "q", "reference_answer": "a"}]}
    )
    run = post(
        "/runs",
        {
            "name": "custom rubric",
            "dataset_version_id": version["id"],
            "prompt_version_id": pv["id"],
            "provider_id": gen["id"],
            "judge_provider_id": j["id"],
            "rubric_version_ids": [r1["id"]],
            "metrics": ["exact_match"],
            "max_requests": 3,
        },
    )
    post("/prompts/" + p["id"] + "/versions", {"template": "changed"})
    post(
        "/datasets/" + d["id"] + "/versions", {"cases": [{"id": "case", "input": "changed", "reference_answer": "new"}]}
    )
    execute.run(run["id"])
    detail = get("/runs/" + run["id"])
    assert detail["status"] == "COMPLETED"
    assert detail["metrics"]["rubric:" + r1["id"]]["mean"] == 0.75
    assert detail["config"]["settings"]["rubrics"]["rubric:" + r1["id"]]["criteria"] == "Check factual accuracy"
    assert get("/runs/" + run["id"] + "/export")["items"][0]["case"]["input"] == "q"
    another = c.post(
        "/api/v1/auth/register", json={"email": f"{uuid4()}@example.test", "password": "secure-test-password"}
    ).json()
    c.headers["Authorization"] = "Bearer " + another["token"]
    assert c.get(path + "/import-jobs/" + job["id"]).status_code == 404


def test_actual_body_limit():
    c = TestClient(app)
    response = c.post(
        "/api/v1/auth/register",
        content=(b"x" * 1000000 for _ in range(9)),
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 413
