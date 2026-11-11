"""HTTP client (FastAPI). Install with the ``api`` extra."""

from __future__ import annotations

from fastapi import APIRouter, FastAPI, HTTPException

from docsplit.pipeline.run_models import RunResult
from docsplit.service import PipelineInfo, SplitRequest, SplitService, UnknownPipeline


def create_app(service: SplitService, *, runs: APIRouter | None = None) -> FastAPI:
    app = FastAPI(title="docsplit", version="0.1.0")
    if runs is not None:
        app.include_router(runs)

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/v1/pipelines")
    async def list_pipelines() -> list[PipelineInfo]:
        return service.pipelines()

    @app.post("/v1/split")
    async def split(request: SplitRequest) -> RunResult:
        try:
            return await service.split(request)
        except UnknownPipeline as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    return app
