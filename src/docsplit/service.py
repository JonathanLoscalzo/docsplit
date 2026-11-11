"""Application service: the single entry point every client (CLI, HTTP, MCP) goes through."""

from __future__ import annotations

from pydantic import BaseModel

from docsplit.core.types import Checklist, Packet
from docsplit.pipeline.pipeline import Pipeline
from docsplit.pipeline.run_models import RunResult


class UnknownPipeline(KeyError):
    pass


class SplitRequest(BaseModel):
    packet: Packet
    checklist: Checklist
    pipeline: str | None = None


class PipelineInfo(BaseModel):
    name: str
    digest: str
    stages: list[str]


class SplitService:
    def __init__(self, pipelines: dict[str, Pipeline], *, default: str | None = None) -> None:
        if not pipelines:
            raise ValueError("at least one pipeline is required")
        self._pipelines = pipelines
        self._default = default or next(iter(pipelines))
        if self._default not in pipelines:
            raise UnknownPipeline(self._default)

    def pipelines(self) -> list[PipelineInfo]:
        return [
            PipelineInfo(
                name=name,
                digest=pipe.spec.digest(),
                stages=[f"{s.step}:{s.use}" for s in pipe.spec.steps],
            )
            for name, pipe in self._pipelines.items()
        ]

    def resolve(self, name: str | None) -> str:
        name = name or self._default
        if name not in self._pipelines:
            raise UnknownPipeline(f"{name!r}; available: {sorted(self._pipelines)}")
        return name

    async def split(self, request: SplitRequest) -> RunResult:
        pipe = self._pipelines[self.resolve(request.pipeline)]
        return await pipe.run(request.packet, request.checklist)
