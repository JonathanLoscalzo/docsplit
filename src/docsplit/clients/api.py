"""HTTP client (FastAPI). Install with the ``api`` extra."""

from __future__ import annotations

from collections.abc import Sequence

from fastapi import APIRouter, FastAPI, HTTPException
from starlette.types import Lifespan

from docsplit.pipeline.run_models import RunResult
from docsplit.service import PipelineInfo, SplitRequest, SplitService, UnknownPipeline


def create_app(
    service: SplitService,
    *,
    routers: Sequence[APIRouter] = (),
    lifespan: Lifespan[FastAPI] | None = None,  # start-up/shutdown hooks for products (background jobs...)
) -> FastAPI:
    app = FastAPI(title="docsplit", version="0.1.0", lifespan=lifespan)
    for router in routers:  # product-specific routes (auth, runs...) live outside the core
        app.include_router(router)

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
