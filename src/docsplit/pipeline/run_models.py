"""What a run produces: the API response (``RunResult``) and the saved record (``RunRecord``)."""

from __future__ import annotations

from typing import Any, Protocol

from pydantic import BaseModel, Field

from docsplit.core.metrics import Metrics
from docsplit.core.types import Checklist, Packet, SplitResult


class StageReport(BaseModel):
    name: str
    use: str
    skipped: bool = False
    status: str = "ok"
    metrics: Metrics = Field(default_factory=Metrics)
    notes: dict[str, Any] = Field(default_factory=dict)


class RunResult(BaseModel):
    """What clients get back."""

    run_id: str
    pipeline: str
    spec_digest: str
    status: str  # ok | failed
    error: str | None = None
    result: SplitResult | None = None
    stages: list[StageReport] = Field(default_factory=list)
    total: Metrics = Field(default_factory=Metrics)
    spans: list[dict[str, Any]] = Field(default_factory=list)
    started_at: str = ""  # UTC, ISO 8601
    finished_at: str = ""
    record_path: str | None = None  # where the full record was saved, if a store is configured


class RunInput(BaseModel):
    packet: Packet
    checklist: Checklist


class RunMetadata(BaseModel):
    run_id: str
    pipeline: str
    spec_digest: str
    spec: dict[str, Any]  # the exact pipeline config that ran (env vars already expanded)
    docsplit_version: str
    started_at: str
    finished_at: str
    status: str
    error: str | None = None
    stages: list[StageReport]
    total: Metrics
    spans: list[dict[str, Any]]


class RunRecord(BaseModel):
    """One file per run: what went in, how it ran, what came out."""

    input: RunInput
    metadata: RunMetadata
    output: SplitResult | None

    @classmethod
    def build(
        cls,
        *,
        run: RunResult,
        packet: Packet,
        checklist: Checklist,
        spec: dict[str, Any],
        docsplit_version: str,
    ) -> RunRecord:
        return cls(
            input=RunInput(packet=packet, checklist=checklist),
            metadata=RunMetadata(
                run_id=run.run_id,
                pipeline=run.pipeline,
                spec_digest=run.spec_digest,
                spec=spec,
                docsplit_version=docsplit_version,
                started_at=run.started_at,
                finished_at=run.finished_at,
                status=run.status,
                error=run.error,
                stages=run.stages,
                total=run.total,
                spans=run.spans,
            ),
            output=run.result,
        )


class ResultStore(Protocol):
    """Where run records go. Returns the location (a path, a URI...)."""

    async def save(self, record: RunRecord) -> str: ...
