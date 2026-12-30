"""Regression tests for defects found in the December 2026 audit (see AUDIT.md)."""

import json
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from evalforge_api.main import app
from evalforge_api.worker import execute, execute_import
from evalforge_api.imports import parse_records, ImportFailure
from evalforge_api.configuration import validate_environment, live_request_limit

PRODUCTION = {
    "EVALFORGE_ENV": "production",
    "DATABASE_URL": "postgresql+psycopg://u:a-very-long-production-password@db:5432/x",
    "REDIS_URL": "redis://redis:6379/0",
    "WEB_ORIGIN": "https://evalforge.example",
}


@pytest.fixture(scope="module")
def client():
    c = TestClient(app, raise_server_exceptions=False)
    auth = c.post(
        "/api/v1/auth/register", json={"email": f"{uuid4()}@example.test", "password": "secure-test-password"}
    ).json()
    c.headers["Authorization"] = "Bearer " + auth["token"]
    pid = c.get("/api/v1/workspaces/" + auth["workspace_id"] + "/projects").json()["items"][0]["id"]
    c.prefix = "/api/v1/projects/" + pid
    c.dataset = c.post(c.prefix + "/datasets", json={"name": "audit"}).json()["id"]
    return c


def raw(c, path, body):
    return c.post(c.prefix + path, content=body.encode(), headers={"Content-Type": "application/json"})


@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_import_rejects_non_finite_json_numbers(client, constant):
    # Python's json module accepts these tokens, PostgreSQL json does not: previously an HTTP 500.
    line = '{"id":"a","input":"q","metadata":{"v":%s}}' % constant
    with pytest.raises(ImportFailure, match="row 1"):
        list(parse_records("jsonl", line))
    with pytest.raises(ImportFailure, match="row 2"):
        list(parse_records("csv", 'id,input,metadata\na,q,"{""v"":%s}"\n' % constant))
    r = client.post(client.prefix + "/datasets/" + client.dataset + "/import", json={"format": "jsonl", "content": line})
    assert r.status_code == 422, r.text
    assert "row 1" in r.json()["detail"]


def test_import_job_with_non_finite_number_fails_cleanly(client, monkeypatch):
    # Previously the worker raised DataError and left the job RUNNING, so the recovery sweep retried it forever.
    monkeypatch.setattr(execute_import, "delay", lambda *args: None)
    content = '{"id":"a","input":"q"}\n{"id":"b","input":"q","metadata":{"v":NaN}}'
    job = client.post(
        client.prefix + "/datasets/" + client.dataset + "/import-jobs", json={"format": "jsonl", "content": content}
    ).json()
    execute_import.run(job["id"])
    status = client.get(client.prefix + "/import-jobs/" + job["id"]).json()
    assert status["status"] == "FAILED" and "row 2" in status["error"]


@pytest.mark.parametrize(
    "path,body",
    [
        ("/datasets/{d}/versions", '{"cases":[{"id":"a","input":"q","metadata":{"v":NaN}}]}'),
        ("/datasets/{d}/versions", '{"cases":[{"id":"a","input":"q","json_schema":{"maximum":Infinity}}]}'),
        ("/policies", '{"name":"p","maximum_p95_latency_ms":Infinity}'),
        ("/policies", '{"name":"p","maximum_p95_latency_ms":"inf"}'),
        ("/traces", '{"name":"t","kind":"agent","data":{"x":-Infinity}}'),
        ("/traces", '{"name":"t","kind":"rag","data":{"answer":"a","retrieved_documents":[],"score":NaN}}'),
    ],
)
def test_request_bodies_reject_non_finite_numbers(client, path, body):
    r = raw(client, path.format(d=client.dataset), body)
    assert r.status_code == 422, (r.status_code, r.text)


def test_run_rejects_infinite_cost_budget(client, monkeypatch):
    monkeypatch.setattr(execute, "delay", lambda *args: None)
    c, p = client, client.prefix
    version = c.post(p + "/datasets/" + c.dataset + "/versions", json={"cases": [{"id": "a", "input": "q"}]}).json()
    prompt = c.post(p + "/prompts", json={"name": "p"}).json()
    pv = c.post(p + "/prompts/" + prompt["id"] + "/versions", json={"template": "{{question}}"}).json()
    provider = c.post(p + "/providers", json={"name": "f", "kind": "fixture", "model": "fixture-precise"}).json()
    body = {
        "name": "r",
        "dataset_version_id": version["id"],
        "prompt_version_id": pv["id"],
        "provider_id": provider["id"],
        "metrics": ["exact_match"],
    }
    assert raw(c, "/runs", json.dumps(body)[:-1] + ',"max_cost":Infinity}').status_code == 422
    assert c.post(p + "/runs", json=body).status_code == 202


@pytest.mark.parametrize("model", ["../../x", "gemini-1.5/../x", "gpt-4o", "gemini-"])
def test_gemini_provider_rejects_invalid_model_at_creation(client, model):
    # Previously accepted and only rejected per case at run time ("Invalid Gemini model identifier").
    r = client.post(client.prefix + "/providers", json={"name": "g", "kind": "gemini", "model": model})
    assert r.status_code == 422, r.text


def test_gemini_provider_accepts_listed_model(client):
    r = client.post(client.prefix + "/providers", json={"name": "g", "kind": "gemini", "model": "gemini-3.5-flash-lite"})
    assert r.status_code == 201, r.text


@pytest.mark.parametrize("value", ["lots", "0", "-5", "1.5"])
def test_invalid_live_request_limit_fails_at_startup(monkeypatch, value):
    # Previously startup passed and every live run creation raised ValueError (HTTP 500).
    for k, v in PRODUCTION.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("EVALFORGE_LIVE_REQUEST_LIMIT", value)
    with pytest.raises(RuntimeError, match="EVALFORGE_LIVE_REQUEST_LIMIT"):
        validate_environment()


def test_valid_live_request_limit(monkeypatch):
    for k, v in PRODUCTION.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("EVALFORGE_LIVE_REQUEST_LIMIT", "50")
    assert validate_environment() == "production"
    assert live_request_limit() == 50
    monkeypatch.delenv("EVALFORGE_LIVE_REQUEST_LIMIT")
    assert live_request_limit() == 200


def _login_status(c, xff=None, email="nobody@example.test"):
    headers = {"X-Forwarded-For": xff} if xff else {}
    return c.post("/api/v1/auth/login", json={"email": email, "password": "wrong-password-1"}, headers=headers).status_code


def _flush_auth_buckets():
    from evalforge_api.main import redis

    for key in redis.scan_iter("ef:rate:auth:*"):
        redis.delete(key)


def _trust_testclient(monkeypatch, hops="1"):
    # Starlette's TestClient reports the peer as the host name "testclient", which is not an IP. Pin a peer address.
    monkeypatch.setenv("EVALFORGE_TRUSTED_PROXY_HOPS", hops)
    monkeypatch.setenv("EVALFORGE_TRUSTED_PROXY_CIDRS", "10.0.0.0/8")
    return TestClient(app, raise_server_exceptions=False, client=("10.1.2.3", 50000))


def test_forwarded_client_ip_separates_login_buckets_when_proxy_trusted(monkeypatch):
    # S1: behind the web proxy every browser user shared one bucket. Distinct forwarded addresses must not.
    c = _trust_testclient(monkeypatch)
    _flush_auth_buckets()
    noisy = f"203.0.113.{uuid4().int % 200 + 1}"
    quiet = f"198.51.100.{uuid4().int % 200 + 1}"
    assert [_login_status(c, noisy) for _ in range(31)][-1] == 429
    assert _login_status(c, quiet) == 401
    _flush_auth_buckets()


def test_forwarded_client_ip_is_ignored_unless_trusted(monkeypatch):
    # Spoofing the header must not buy a fresh bucket when no trusted proxy is configured (the default).
    monkeypatch.delenv("EVALFORGE_TRUSTED_PROXY_HOPS", raising=False)
    monkeypatch.delenv("EVALFORGE_TRUSTED_PROXY_CIDRS", raising=False)
    c = TestClient(app, raise_server_exceptions=False)
    _flush_auth_buckets()
    statuses = [_login_status(c, f"203.0.113.{i + 1}") for i in range(31)]
    assert statuses[-1] == 429
    _flush_auth_buckets()


def test_spoofed_leading_entries_do_not_buy_new_login_buckets(monkeypatch):
    c = _trust_testclient(monkeypatch)
    _flush_auth_buckets()
    real = f"203.0.113.{uuid4().int % 200 + 1}"
    statuses = [_login_status(c, f"192.0.2.{i + 1}, {real}") for i in range(31)]
    assert statuses[-1] == 429
    _flush_auth_buckets()


def test_ipv6_addresses_in_one_64_share_a_login_bucket(monkeypatch):
    c = _trust_testclient(monkeypatch)
    _flush_auth_buckets()
    prefix = f"2001:db8:{uuid4().hex[:4]}:{uuid4().hex[:4]}"
    statuses = [_login_status(c, f"{prefix}:{i + 1}::{i + 7}") for i in range(31)]
    assert statuses[-1] == 429
    assert _login_status(c, f"2001:db8:{uuid4().hex[:4]}:{uuid4().hex[:4]}::1") == 401
    _flush_auth_buckets()


def test_ipv4_mapped_ipv6_shares_the_ipv4_login_bucket(monkeypatch):
    c = _trust_testclient(monkeypatch)
    _flush_auth_buckets()
    last = uuid4().int % 200 + 1
    statuses = [_login_status(c, f"203.0.113.{last}" if i % 2 else f"::ffff:203.0.113.{last}") for i in range(31)]
    assert statuses[-1] == 429
    _flush_auth_buckets()


def test_invalid_forwarded_client_ip_falls_back_to_peer(monkeypatch):
    c = _trust_testclient(monkeypatch)
    _flush_auth_buckets()
    statuses = [_login_status(c, "not-an-ip") for _ in range(31)]
    assert statuses[-1] == 429
    _flush_auth_buckets()


def test_login_verifies_a_hash_for_unknown_emails(monkeypatch):
    # S2 (timing): unknown emails must cost one Argon2 verification like known emails.
    from evalforge_api import main

    calls = []
    real = main.passwords

    class Spy:
        def verify(self, h, p):
            calls.append(h)
            return real.verify(h, p)

    monkeypatch.setattr(main, "passwords", Spy())
    c = TestClient(app, raise_server_exceptions=False)
    _flush_auth_buckets()
    assert _login_status(c, email=f"{uuid4()}@example.test") == 401
    assert calls == [main.DUMMY_HASH]
    _flush_auth_buckets()
