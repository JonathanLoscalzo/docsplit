"""Web-facing runs API: Supabase JWT in, a row in ``runs`` out.

Flow: browser uploads a PDF to Storage -> POST /v1/runs {packet_id, checklist} (Supabase access token)
-> 202 + run_id -> the engine downloads the PDF, runs the default pipeline and updates the ``runs`` row
(the browser follows it with Supabase Realtime). Talks to Supabase over plain REST with the service key.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import shutil
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException
from pydantic import BaseModel, ValidationError, model_validator

from docsplit.core import pdfium
from docsplit.core.credentials import use_credentials
from docsplit.core.types import Checklist, Packet
from docsplit.service import SplitRequest, SplitService, UnknownPipeline

log = logging.getLogger(__name__)


def decrypt_secret(blob: str, key_b64: str) -> dict[str, str]:
    """AES-256-GCM, base64(iv[12] | ciphertext | tag[16]); written by the web app with the same key."""
    raw = base64.b64decode(blob)
    return json.loads(AESGCM(base64.b64decode(key_b64)).decrypt(raw[:12], raw[12:], None))


class Supabase:
    def __init__(self, url: str, service_key: str, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._http = httpx.AsyncClient(
            base_url=url.rstrip("/"),
            headers={"apikey": service_key, "Authorization": f"Bearer {service_key}"},
            transport=transport,
            timeout=60,
        )

    async def user_email(self, token: str) -> str | None:
        # asking Auth works for any JWT signing setup (HS256 or JWKS); one extra request per run
        r = await self._http.get("/auth/v1/user", headers={"Authorization": f"Bearer {token}"})
        return r.json().get("email") if r.status_code == 200 else None

    async def is_admin(self, email: str) -> bool:
        r = await self._http.get("/rest/v1/admins", params={"select": "email"})
        r.raise_for_status()
        return email.lower() in {row["email"].lower() for row in r.json()}

    async def one(self, table: str, **eq: str) -> dict[str, Any] | None:
        params = {"select": "*", "limit": "1", **{k: f"eq.{v}" for k, v in eq.items()}}
        r = await self._http.get(f"/rest/v1/{table}", params=params)
        r.raise_for_status()
        return r.json()[0] if r.json() else None

    async def insert_run(self, row: dict[str, Any]) -> dict[str, Any]:
        r = await self._http.post("/rest/v1/runs", json=row, headers={"Prefer": "return=representation"})
        r.raise_for_status()
        return r.json()[0]

    async def update_run(self, run_id: str, patch: dict[str, Any]) -> None:
        r = await self._http.patch("/rest/v1/runs", params={"id": f"eq.{run_id}"}, json=patch)
        r.raise_for_status()

    async def reap_stuck(self, max_age: timedelta) -> int:
        """Mark runs that never finished (process recycled, crashed...) as failed. Returns how many."""
        now = datetime.now(UTC)
        r = await self._http.patch(
            "/rest/v1/runs",
            params={"status": "in.(queued,running)", "created_at": f"lt.{(now - max_age).isoformat()}"},
            json={
                "status": "failed",
                "error": f"Interrupted: no result after {int(max_age.total_seconds() // 60)} min "
                "(the server restarted or the run was lost). Run it again.",
                "finished_at": now.isoformat(),
            },
            headers={"Prefer": "return=representation"},
        )
        r.raise_for_status()
        return len(r.json())

    async def download(self, bucket: str, path: str, dest: Path) -> None:
        async with self._http.stream("GET", f"/storage/v1/object/{bucket}/{path}") as r:
            r.raise_for_status()
            with dest.open("wb") as f:
                async for chunk in r.aiter_bytes():
                    f.write(chunk)


class RunRequest(BaseModel):
    packet_id: str
    checklist: Checklist | None = None  # inline checklist...
    checklist_id: str | None = None  # ...or one saved in the library (read from the DB)
    credential_id: str | None = None  # bring-your-own provider key; None = the server's own env

    @model_validator(mode="after")
    def _exactly_one_checklist(self) -> RunRequest:
        if (self.checklist is None) == (self.checklist_id is None):
            raise ValueError("send exactly one of `checklist` or `checklist_id`")
        return self


class RunAccepted(BaseModel):
    run_id: str


def runs_router(service: SplitService, db: Supabase, *, bucket: str = "packets") -> APIRouter:
    router = APIRouter()

    async def admin(authorization: str | None = Header(default=None)) -> dict[str, str]:
        token = (authorization or "").removeprefix("Bearer ").strip()
        email = await db.user_email(token) if token else None
        if not email:
            raise HTTPException(401, "invalid or missing token")
        if not await db.is_admin(email):
            raise HTTPException(403, "not a super-admin")
        return {"email": email, "token": token}

    async def execute(
        run: dict[str, Any],
        packet_row: dict[str, Any],
        checklist: Checklist,
        pipeline: str | None,
        creds: dict[str, str] | None,
    ) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="docsplit-run-"))
        try:
            await db.update_run(run["id"], {"status": "running"})
            local = tmp / "packet.pdf"
            await db.download(bucket, packet_row["storage_path"], local)
            packet = Packet(
                id=packet_row["id"],
                uri=str(local),
                page_count=pdfium.page_count(local),
                size_bytes=local.stat().st_size,
            )
            with use_credentials(creds):
                res = await service.split(SplitRequest(packet=packet, checklist=checklist, pipeline=pipeline))
            await db.update_run(
                run["id"],
                {
                    "status": "succeeded" if res.status == "ok" else "failed",
                    "error": res.error,
                    "pipeline": res.pipeline,
                    "spec_digest": res.spec_digest,
                    "metadata": {
                        "stages": [s.model_dump() for s in res.stages],
                        "total": res.total.model_dump(),
                        "spans": res.spans,
                        "started_at": res.started_at,
                        "finished_at": res.finished_at,
                    },
                    "output": res.result.model_dump() if res.result else None,
                    "tokens": res.total.tokens_in + res.total.tokens_out,
                    "cost": res.total.cost_usd,
                    "duration_ms": int(res.total.duration_s * 1000),
                    "finished_at": res.finished_at or None,
                },
            )
        except asyncio.CancelledError:  # graceful shutdown (SIGTERM): say so instead of leaving 'running'
            await asyncio.shield(
                db.update_run(
                    run["id"], {"status": "failed", "error": "Interrupted: the server shut down. Run it again."}
                )
            )
            raise
        except Exception as exc:  # the row must never stay 'running'
            log.exception("run %s failed", run["id"])
            await db.update_run(run["id"], {"status": "failed", "error": f"{type(exc).__name__}: {exc}"})
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    @router.post("/v1/runs", status_code=202, dependencies=[Depends(admin)])
    async def create_run(body: RunRequest, tasks: BackgroundTasks) -> RunAccepted:
        packet_row = await db.one("packets", id=body.packet_id)
        if packet_row is None:
            raise HTTPException(404, "packet not found")
        setting = await db.one("settings", key="default_pipeline")
        pipeline = setting["value"] if setting else None
        try:
            name = service.resolve(pipeline)
        except UnknownPipeline as exc:
            raise HTTPException(500, f"default pipeline misconfigured: {exc}") from exc
        checklist = body.checklist
        if body.checklist_id:
            row = await db.one("checklists", id=body.checklist_id)
            if row is None:
                raise HTTPException(404, "checklist not found")
            try:
                checklist = Checklist(items=row["items"], version=row["created_at"])
            except ValidationError as exc:
                raise HTTPException(422, f"saved checklist is invalid: {exc.errors()[0]['msg']}") from exc
        if checklist is None:  # unreachable: RunRequest guarantees one of them
            raise HTTPException(422, "no checklist")
        creds = None
        if body.credential_id:
            row = await db.one("provider_credentials", id=body.credential_id)
            key = os.environ.get("CREDENTIALS_KEY")
            if row is None or not key:
                raise HTTPException(400, "credential not found or CREDENTIALS_KEY not configured")
            creds = {**row["config"], **decrypt_secret(row["secret_enc"], key)}
        run = await db.insert_run(
            {
                "owner": packet_row["owner"],
                "packet_id": body.packet_id,
                "checklist": checklist.model_dump(),
                "pipeline": name,
            }
        )
        tasks.add_task(execute, run, packet_row, checklist, name, creds)
        return RunAccepted(run_id=run["id"])

    return router


async def reap_forever(db: Supabase, *, max_age: timedelta, interval_s: float) -> None:
    """Background loop: every ``interval_s`` seconds fail the runs older than ``max_age`` that never finished."""
    while True:
        try:
            if n := await db.reap_stuck(max_age):
                log.warning("marked %d stuck run(s) as failed", n)
        except Exception:  # a flaky DB call must not kill the loop
            log.exception("reaper pass failed")
        await asyncio.sleep(interval_s)
