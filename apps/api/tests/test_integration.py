from uuid import uuid4
from fastapi.testclient import TestClient
from evalforge_api.main import app


def test_isolation_and_versioning():
    client = TestClient(app)

    def user():
        r = client.post(
            "/api/v1/auth/register", json={"email": f"{uuid4()}@example.test", "password": "secure-test-password"}
        )
        assert r.status_code == 201, r.text
        data = r.json()
        headers = {"Authorization": "Bearer " + data["token"]}
        p = client.get("/api/v1/workspaces/" + data["workspace_id"] + "/projects", headers=headers).json()["items"][0]
        return headers, p["id"]

    a, pid = user()
    b, other = user()
    prefix = "/api/v1/projects/" + pid
    assert client.get(prefix + "/datasets", headers=b).status_code == 404
    assert client.get(prefix + "/datasets").status_code == 401
    dataset = client.post(prefix + "/datasets", headers=a, json={"name": "test"}).json()
    source = prefix + "/datasets/" + dataset["id"]
    v1 = client.post(
        source + "/versions", headers=a, json={"cases": [{"id": "1", "input": "q", "reference_answer": "a"}]}
    ).json()
    v2 = client.post(
        source + "/versions", headers=a, json={"cases": [{"id": "1", "input": "q", "reference_answer": "b"}]}
    ).json()
    assert v1["number"] == 1 and v2["number"] == 2
    assert (
        client.get(prefix + "/versions/" + v1["id"] + "/cases", headers=a).json()["items"][0]["reference_answer"] == "a"
    )
    assert client.get("/api/v1/projects/" + other + "/versions/" + v1["id"] + "/cases", headers=b).status_code == 404
    key = client.post(prefix + "/api-keys", headers=a, json={"name": "CI"}).json()
    api = {"Authorization": "Bearer " + key["token"]}
    assert client.get(prefix + "/datasets", headers=api).status_code == 200
    assert client.get("/api/v1/projects/" + other + "/datasets", headers=api).status_code == 404
    assert client.delete(prefix + "/api-keys/" + key["id"], headers=a).status_code == 200
    assert client.get(prefix + "/datasets", headers=api).status_code == 401
