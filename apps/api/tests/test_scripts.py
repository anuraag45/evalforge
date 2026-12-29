"""Behavior of operator scripts when the environment is not ready (see AUDIT.md, features added)."""

import importlib.util
from pathlib import Path
import httpx
import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "live_gemini_demo.py"


def load():
    spec = importlib.util.spec_from_file_location("live_gemini_demo", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def patch_client(monkeypatch, module, handler):
    real = httpx.Client
    monkeypatch.setattr(module.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))


def test_live_demo_explains_unreachable_api(monkeypatch):
    module = load()

    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    patch_client(monkeypatch, module, handler)
    with pytest.raises(SystemExit, match="Cannot reach the EvalForge API"):
        module.run()


def test_live_demo_does_not_overwrite_results_when_run_fails(monkeypatch, tmp_path):
    module = load()
    written = []
    monkeypatch.setattr(Path, "write_text", lambda self, *a, **k: written.append(self))

    def handler(request):
        path = request.url.path
        if path.endswith("/auth/login"):
            return httpx.Response(200, json={"token": "t"})
        if path.endswith("/workspaces") and request.method == "GET":
            return httpx.Response(200, json={"items": [{"id": "w"}]})
        if path.endswith("/export"):
            item = {
                "case": {"id": "return"},
                "status": "ERROR",
                "response": None,
                "metrics": {},
                "error": "missing credentials",
            }
            return httpx.Response(200, json={"items": [item]})
        if request.method == "GET":
            return httpx.Response(200, json={"id": "r", "status": "FAILED", "progress": {}, "metrics": {}})
        return httpx.Response(200, json={"id": "x"})

    patch_client(monkeypatch, module, handler)
    with pytest.raises(SystemExit, match="missing credentials"):
        module.run()
    assert written == []
