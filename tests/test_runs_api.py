"""Contract test for /v1/runs against a fake Supabase (httpx MockTransport)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from docsplit.clients.api import create_app
from docsplit.clients.runs import Supabase, runs_router
from docsplit.core.registry import Registry
from docsplit.pipeline.loader import load_pipelines
from docsplit.service import SplitService

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
PDF = (EXAMPLES / "packet" / "packet.pdf").read_bytes()
PACKET = {"id": "pk1", "owner": "u1", "storage_path": "u1/packet.pdf"}


class FakeSupabase:
    def __init__(self, default_pipeline: str | None = "ocr_llm") -> None:
        self.runs: dict[str, dict[str, Any]] = {}
        self.default_pipeline = default_pipeline

    def __call__(self, req: httpx.Request) -> httpx.Response:
        path, q = req.url.path, dict(req.url.params)
        auth = req.headers["authorization"]
        if path == "/auth/v1/user":
            emails = {"Bearer admin-jwt": "Admin@Example.com", "Bearer rando-jwt": "rando@example.com"}
            return httpx.Response(200, json={"email": emails[auth]}) if auth in emails else httpx.Response(401)
        if path == "/rest/v1/admins":
            return httpx.Response(200, json=[{"email": "admin@example.com"}])
        if path == "/rest/v1/packets":
            return httpx.Response(200, json=[PACKET] if q["id"] == "eq.pk1" else [])
        if path == "/rest/v1/settings":
            return httpx.Response(200, json=[{"value": self.default_pipeline}] if self.default_pipeline else [])
        if path == "/storage/v1/object/packets/u1/packet.pdf":
            return httpx.Response(200, content=PDF)
        if path == "/rest/v1/runs" and req.method == "POST":
            row = {"id": "run1", **json.loads(req.content)}
            self.runs["run1"] = row
            return httpx.Response(201, json=[row])
        if path == "/rest/v1/runs" and req.method == "PATCH":
            self.runs[q["id"].removeprefix("eq.")].update(json.loads(req.content))
            return httpx.Response(204)
        raise AssertionError(f"unexpected {req.method} {path}")


@pytest.fixture
def fake() -> FakeSupabase:
    return FakeSupabase()


def client(registry: Registry, fake: FakeSupabase) -> httpx.AsyncClient:
    service = SplitService(load_pipelines(EXAMPLES / "pipelines", registry))
    db = Supabase("http://supabase", "service-key", transport=httpx.MockTransport(fake))
    app = create_app(service, runs=runs_router(service, db))
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


BODY = {"packet_id": "pk1", "checklist": {"items": [{"id": "FORM_A", "name": "Form A"}]}}


async def test_run_succeeds_and_is_recorded(registry: Registry, fake: FakeSupabase) -> None:
    async with client(registry, fake) as http:
        r = await http.post("/v1/runs", json=BODY, headers={"Authorization": "Bearer admin-jwt"})
    assert r.status_code == 202 and r.json() == {"run_id": "run1"}
    row = fake.runs["run1"]
    assert row["pipeline"] == "ocr_llm"
    assert row["status"] == "succeeded", row
    assert row["metadata"]["stages"] and "output" in row


@pytest.mark.parametrize(
    ("headers", "code"),
    [({}, 401), ({"Authorization": "Bearer bad"}, 401), ({"Authorization": "Bearer rando-jwt"}, 403)],
)
async def test_only_super_admins(registry: Registry, fake: FakeSupabase, headers: dict[str, str], code: int) -> None:
    async with client(registry, fake) as http:
        r = await http.post("/v1/runs", json=BODY, headers=headers)
    assert r.status_code == code and not fake.runs


async def test_unknown_packet_404(registry: Registry, fake: FakeSupabase) -> None:
    async with client(registry, fake) as http:
        r = await http.post(
            "/v1/runs", json={**BODY, "packet_id": "nope"}, headers={"Authorization": "Bearer admin-jwt"}
        )
    assert r.status_code == 404


async def test_bad_default_pipeline_is_a_clear_500(registry: Registry) -> None:
    async with client(registry, FakeSupabase(default_pipeline="ghost")) as http:
        r = await http.post("/v1/runs", json=BODY, headers={"Authorization": "Bearer admin-jwt"})
    assert r.status_code == 500 and "ghost" in r.json()["detail"]


NODE_BLOB = "AgICAgICAgICAgICfPSoOSMIqpiq7obqL8zvxsfGpc2WWaiu2ZFyIoSoiBy0tjSuuA=="
KEY = "AQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQE="


def test_decrypts_what_the_web_app_encrypts() -> None:
    from docsplit.clients.runs import decrypt_secret

    assert decrypt_secret(NODE_BLOB, KEY) == {"api_key": "sk-test"}


async def test_run_uses_the_selected_credential(
    registry: Registry, fake: FakeSupabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    from docsplit.core.credentials import current_credentials

    monkeypatch.setenv("CREDENTIALS_KEY", KEY)
    orig = fake.__call__
    cred = {"id": "c1", "config": {"model": "openrouter/x"}, "secret_enc": NODE_BLOB}

    def with_cred(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/rest/v1/provider_credentials":
            return httpx.Response(200, json=[cred])
        return orig(req)

    seen: dict[str, str] = {}
    service = SplitService(load_pipelines(EXAMPLES / "pipelines", registry))
    real_split = service.split

    async def spy(request):  # type: ignore[no-untyped-def]
        seen.update(current_credentials())
        return await real_split(request)

    monkeypatch.setattr(service, "split", spy)
    db = Supabase("http://supabase", "service-key", transport=httpx.MockTransport(with_cred))
    app = create_app(service, runs=runs_router(service, db))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as http:
        r = await http.post(
            "/v1/runs", json={**BODY, "credential_id": "c1"}, headers={"Authorization": "Bearer admin-jwt"}
        )
    assert r.status_code == 202
    assert seen == {"model": "openrouter/x", "api_key": "sk-test"}
    assert current_credentials() == {}  # never leaks outside the run
