"""Contract test for /v1/runs against a fake Supabase (httpx MockTransport)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from docsplit.clients.api import create_app
from docsplit.core.registry import Registry
from docsplit.pipeline.loader import load_pipelines
from docsplit.service import SplitService
from docsplit_api.runs import Supabase, runs_router

EXAMPLES = Path(__file__).resolve().parents[3] / "examples"
PDF = (EXAMPLES / "packet" / "packet.pdf").read_bytes()
PACKET = {"id": "pk1", "owner": "u1", "storage_path": "u1/packet.pdf"}
SAVED_CHECKLIST = {
    "id": "cl1",
    "name": "Mi checklist",
    "created_at": "2026-11-11T00:00:00+00:00",
    "items": [{"id": "FORMULARIO", "name": "Formulario"}, {"id": "ORDENANZA", "name": "Ordenanza"}],
}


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
        if path == "/rest/v1/checklists":
            return httpx.Response(200, json=[SAVED_CHECKLIST] if q["id"] == "eq.cl1" else [])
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
    app = create_app(service, routers=[runs_router(service, db)])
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
    from docsplit_api.runs import decrypt_secret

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
    app = create_app(service, routers=[runs_router(service, db)])
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as http:
        r = await http.post(
            "/v1/runs", json={**BODY, "credential_id": "c1"}, headers={"Authorization": "Bearer admin-jwt"}
        )
    assert r.status_code == 202
    assert seen == {"model": "openrouter/x", "api_key": "sk-test"}
    assert current_credentials() == {}  # never leaks outside the run


AUTH = {"Authorization": "Bearer admin-jwt"}


async def test_run_with_a_saved_checklist_reads_it_from_the_db_and_snapshots_it(
    registry: Registry, fake: FakeSupabase
) -> None:
    async with client(registry, fake) as http:
        r = await http.post("/v1/runs", json={"packet_id": "pk1", "checklist_id": "cl1"}, headers=AUTH)
    assert r.status_code == 202
    snapshot = fake.runs["run1"]["checklist"]
    assert [i["id"] for i in snapshot["items"]] == ["FORMULARIO", "ORDENANZA"]
    assert (
        snapshot["version"] == "2026-11-11T00:00:00+00:00"
    )  # a run keeps what it ran with, even if the library changes


async def test_unknown_saved_checklist_is_404(registry: Registry, fake: FakeSupabase) -> None:
    async with client(registry, fake) as http:
        r = await http.post("/v1/runs", json={"packet_id": "pk1", "checklist_id": "nope"}, headers=AUTH)
    assert r.status_code == 404 and not fake.runs


@pytest.mark.parametrize(
    "extra",
    [{}, {"checklist": {"items": [{"id": "A", "name": "A"}]}, "checklist_id": "cl1"}],
    ids=["neither", "both"],
)
async def test_exactly_one_checklist_source(registry: Registry, fake: FakeSupabase, extra: dict[str, object]) -> None:
    async with client(registry, fake) as http:
        r = await http.post("/v1/runs", json={"packet_id": "pk1", **extra}, headers=AUTH)
    assert r.status_code == 422 and not fake.runs


# ---- reaper: runs that never finished -------------------------------------------------------------------------


def _db(handler) -> Supabase:  # type: ignore[no-untyped-def]
    return Supabase("http://supabase", "service-key", transport=httpx.MockTransport(handler))


async def test_reaper_fails_old_unfinished_runs_and_only_those() -> None:
    from datetime import UTC, datetime, timedelta

    seen: dict[str, Any] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["params"] = dict(req.url.params)
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json=[{"id": "r1"}, {"id": "r2"}])

    n = await _db(handler).reap_stuck(timedelta(minutes=90))
    assert n == 2
    assert seen["params"]["status"] == "in.(queued,running)"  # never touches succeeded/failed runs
    cutoff = datetime.fromisoformat(seen["params"]["created_at"].removeprefix("lt."))
    assert abs((datetime.now(UTC) - timedelta(minutes=90)) - cutoff) < timedelta(seconds=5)
    assert seen["body"]["status"] == "failed" and "Interrupted" in seen["body"]["error"]
    assert "90 min" in seen["body"]["error"] and seen["body"]["finished_at"]


async def test_reaper_loop_survives_a_failing_pass() -> None:
    import asyncio
    from datetime import timedelta

    from docsplit_api.runs import reap_forever

    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(500) if calls["n"] == 1 else httpx.Response(200, json=[])

    task = asyncio.create_task(reap_forever(_db(handler), max_age=timedelta(minutes=1), interval_s=0.01))
    await asyncio.sleep(0.2)
    task.cancel()
    assert calls["n"] >= 2  # the 500 did not end the loop
