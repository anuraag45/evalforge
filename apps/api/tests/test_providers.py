import httpx
import pytest
from evalforge_api.providers import generate, judge
from evalforge_api.schemas import ProviderInput


@pytest.mark.parametrize(
    "kind,usage,body",
    [
        (
            "openai",
            {"prompt_tokens": 10, "completion_tokens": 5},
            {"choices": [{"message": {"content": "answer"}, "finish_reason": "stop"}]},
        ),
        (
            "anthropic",
            {"input_tokens": 10, "output_tokens": 5},
            {"content": [{"type": "text", "text": "answer"}], "stop_reason": "end_turn"},
        ),
    ],
)
def test_live_adapters_controlled(monkeypatch, kind, usage, body):
    monkeypatch.setenv("OPENAI_API_KEY", "controlled-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "controlled-key")

    def post(url, **kwargs):
        assert url.startswith("https://")
        assert kwargs["follow_redirects"] is False
        return httpx.Response(200, json={**body, "usage": usage}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    settings = ProviderInput(name="test", kind=kind, model="test-model", input_price=2, output_price=4).model_dump()
    result = generate(settings, "system", "question", {"id": "case"})
    assert result["content"] == "answer"
    assert result["tokens"] == 15
    assert result["cost"] == pytest.approx(0.00004)


def test_provider_retry(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "controlled")
    calls = []

    def post(url, **kwargs):
        calls.append(url)
        return httpx.Response(
            429 if len(calls) == 1 else 200,
            json={"choices": [{"message": {"content": "ok"}}]},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx, "post", post)
    settings = ProviderInput(name="test", kind="openai", model="model", retries=1).model_dump()
    assert generate(settings, "", "", {"id": "case"})["content"] == "ok"
    assert len(calls) == 2


def test_fixture_and_unavailable_judge():
    settings = ProviderInput(name="test", kind="fixture", model="fixture-precise").model_dump()
    result = generate(settings, "", "question", {"id": "case", "reference_answer": "a"})
    assert result["simulated"] is True
    assert result["latency_ms"] >= 0
    assert judge("groundedness", {"input": "q"}, result, settings)[0] is None
