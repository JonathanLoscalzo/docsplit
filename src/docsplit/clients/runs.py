"""Web-facing runs API: Supabase JWT in, a row in ``runs`` out. Install with the ``api`` extra.

Flow: browser uploads a PDF to Storage -> POST /v1/runs {packet_id, checklist} (Supabase access token)
-> 202 + run_id -> the engine downloads the PDF, runs the default pipeline and updates the ``runs`` row
(the browser follows it with Supabase Realtime). Talks to Supabase over plain REST with the service key.
"""

from __future__ import annotations

import logging
import shutil
import tempfile
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException
from pydantic import BaseModel

from docsplit.core import pdfium
from docsplit.core.types import Checklist, Packet
from docsplit.service import SplitRequest, SplitService, UnknownPipeline

log = logging.getLogger(__name__)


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

    async def download(self, bucket: str, path: str, dest: Path) -> None:
        async with self._http.stream("GET", f"/storage/v1/object/{bucket}/{path}") as r:
            r.raise_for_status()
            with dest.open("wb") as f:
                async for chunk in r.aiter_bytes():
                    f.write(chunk)


class RunRequest(BaseModel):
    packet_id: str
    checklist: Checklist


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
        run: dict[str, Any], packet_row: dict[str, Any], checklist: Checklist, pipeline: str | None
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
        run = await db.insert_run(
            {
                "owner": packet_row["owner"],
                "packet_id": body.packet_id,
                "checklist": body.checklist.model_dump(),
                "pipeline": name,
            }
        )
        tasks.add_task(execute, run, packet_row, body.checklist, name)
        return RunAccepted(run_id=run["id"])

    return router
