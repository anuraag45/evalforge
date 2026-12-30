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


PRIVATE_USER_SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "create_private_user.py"
FIXTURE_PASSWORD = "fixture-only-pw-" + "x7Qm2"


def load_private_user():
    spec = importlib.util.spec_from_file_location("create_private_user", PRIVATE_USER_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_private_user_stores_hash_never_prints_password_and_is_idempotent(monkeypatch, capsys):
    from uuid import uuid4
    from sqlalchemy import select
    from evalforge_api.db import Membership, Project, Session, User

    module = load_private_user()
    email = f"{uuid4()}@example.test"
    monkeypatch.setenv("EVALFORGE_ALLOW_REGISTRATION", "false")
    monkeypatch.setenv("EVALFORGE_NEW_PASSWORD", FIXTURE_PASSWORD)
    module.main(["--email", email.upper()])
    module.main(["--email", email])
    out = capsys.readouterr()
    assert FIXTURE_PASSWORD not in out.out + out.err
    assert "already exists" in out.out
    with Session() as db:
        users = db.scalars(select(User).where(User.email == email)).all()
        assert len(users) == 1
        stored = users[0].password_hash
        assert stored != FIXTURE_PASSWORD and FIXTURE_PASSWORD not in stored and stored.startswith("$argon2")
        member = db.scalar(select(Membership).where(Membership.user_id == users[0].id))
        assert member.role == "owner"
        assert db.scalar(select(Project).where(Project.workspace_id == member.workspace_id))


def test_private_user_rejects_short_password_without_echoing_it(monkeypatch, capsys):
    module = load_private_user()
    monkeypatch.setenv("EVALFORGE_NEW_PASSWORD", "short-pw")
    with pytest.raises(SystemExit) as caught:
        module.main(["--email", "a@example.test"])
    assert "short-pw" not in str(caught.value)
    out = capsys.readouterr()
    assert "short-pw" not in out.out + out.err


def test_private_user_without_password_source_fails(monkeypatch):
    module = load_private_user()
    monkeypatch.delenv("EVALFORGE_NEW_PASSWORD", raising=False)
    monkeypatch.setattr(module.sys.stdin, "isatty", lambda: False, raising=False)
    with pytest.raises(SystemExit, match="EVALFORGE_NEW_PASSWORD"):
        module.main(["--email", "a@example.test"])
