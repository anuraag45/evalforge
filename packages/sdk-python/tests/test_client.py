import httpx
from evalforge import EvalForgeClient


def test_dataset_client():
    c = EvalForgeClient("https://example.test", "secret", "project")

    def handler(request):
        assert request.headers["Authorization"] == "Bearer secret"
        assert request.url.path == "/api/v1/projects/project/datasets"
        return httpx.Response(
            201, json={"id": "d", "name": "dataset", "project_id": "project"}
        )

    c.http.close()
    c.http = httpx.Client(
        base_url="https://example.test/api/v1/projects/project",
        headers={"Authorization": "Bearer secret"},
        transport=httpx.MockTransport(handler),
    )
    assert c.datasets.create("dataset").id == "d"
    c.close()
