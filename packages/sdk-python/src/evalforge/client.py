from __future__ import annotations
import time
from typing import Any
from dataclasses import dataclass
import httpx


class EvalForgeError(RuntimeError):
    pass


@dataclass(frozen=True)
class Dataset:
    id: str
    name: str
    project_id: str


class EvalForgeClient:
    def __init__(
        self, base_url: str, api_key: str, project_id: str, timeout: float = 30
    ):
        self.project_id = project_id
        self.http = httpx.Client(
            base_url=base_url.rstrip("/") + "/api/v1/projects/" + project_id,
            headers={"Authorization": "Bearer " + api_key},
            timeout=timeout,
        )
        self.datasets = Datasets(self)
        self.evaluations = Evaluations(self)

    def request(self, method: str, path: str, body: Any = None) -> dict[str, Any]:
        for attempt in range(3 if method == "GET" else 1):
            try:
                response = self.http.request(method, path, json=body)
                if (
                    method == "GET"
                    and response.status_code in (429, 502, 503, 504)
                    and attempt < 2
                ):
                    time.sleep(0.25 * 2**attempt)
                    continue
                response.raise_for_status()
                return response.json()
            except httpx.HTTPStatusError as error:
                raise EvalForgeError(
                    f"HTTP {error.response.status_code}: {error.response.text[:500]}"
                ) from None
            except httpx.RequestError as error:
                if method != "GET" or attempt == 2:
                    raise EvalForgeError("Connection failed") from error
                time.sleep(0.25 * 2**attempt)
        raise EvalForgeError("Request failed")

    def submit_trace(self, trace: dict[str, Any]) -> dict[str, Any]:
        return self.request("POST", "/traces", trace)

    def regression(
        self, baseline_id: str, policy_id: str, candidate_id: str
    ) -> dict[str, Any]:
        return self.request(
            "POST",
            "/regressions",
            {
                "baseline_id": baseline_id,
                "policy_id": policy_id,
                "candidate_id": candidate_id,
            },
        )

    def close(self) -> None:
        self.http.close()

    def __enter__(self) -> EvalForgeClient:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()


class Datasets:
    def __init__(self, client: EvalForgeClient):
        self.client = client

    def create(self, name: str) -> Dataset:
        data = self.client.request("POST", "/datasets", {"name": name})
        return Dataset(data["id"], data["name"], data["project_id"])

    def list(self) -> list[dict[str, Any]]:
        return self.client.request("GET", "/datasets")["items"]

    def upload(
        self, dataset_id: str, content: str, format: str = "jsonl"
    ) -> dict[str, Any]:
        return self.client.request(
            "POST",
            f"/datasets/{dataset_id}/import",
            {"format": format, "content": content},
        )

    def retrieve(self, version_id: str) -> dict[str, Any]:
        return self.client.request("GET", f"/versions/{version_id}/export")


class Evaluations:
    def __init__(self, client: EvalForgeClient):
        self.client = client

    def start(
        self,
        *,
        name: str,
        dataset_version_id: str,
        prompt_version_id: str,
        provider_id: str,
        metrics: list[str],
        max_requests: int = 1000,
        max_cost: float | None = None,
        concurrency: int = 1,
        k: int = 5,
    ) -> dict[str, Any]:
        return self.client.request(
            "POST",
            "/runs",
            {
                "name": name,
                "dataset_version_id": dataset_version_id,
                "prompt_version_id": prompt_version_id,
                "provider_id": provider_id,
                "metrics": metrics,
                "max_requests": max_requests,
                "max_cost": max_cost,
                "concurrency": concurrency,
                "k": k,
            },
        )

    def status(self, run_id: str) -> dict[str, Any]:
        return self.client.request("GET", f"/runs/{run_id}")

    def wait(
        self, run_id: str, timeout: float = 300, interval: float = 1
    ) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            run = self.status(run_id)
            if run["status"] in (
                "COMPLETED",
                "COMPLETED_WITH_ERRORS",
                "FAILED",
                "CANCELLED",
            ):
                return run
            time.sleep(interval)
        raise EvalForgeError("Evaluation wait timed out")

    def results(self, run_id: str) -> dict[str, Any]:
        return self.client.request("GET", f"/runs/{run_id}/export")
