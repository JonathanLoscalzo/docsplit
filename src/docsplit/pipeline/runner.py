"""Runners decide *where* pipelines execute. The default one stays in-process on asyncio."""

from __future__ import annotations

import asyncio
from typing import Protocol

from docsplit.core.types import Checklist, Packet
from docsplit.pipeline.pipeline import Pipeline
from docsplit.pipeline.run_models import RunResult

Job = tuple[Packet, Checklist]


class Runner(Protocol):
    """Extension point: a FastStream or Temporal runner implements the same method."""

    async def run_many(self, pipeline: Pipeline, jobs: list[Job]) -> list[RunResult]: ...


class InProcessRunner:
    """Runs jobs concurrently in this event loop; the pipeline's shared limits bound the work."""

    def __init__(self, *, concurrency: int = 8) -> None:
        self.concurrency = concurrency

    async def run_many(self, pipeline: Pipeline, jobs: list[Job]) -> list[RunResult]:
        gate = asyncio.Semaphore(self.concurrency)

        async def one(job: Job) -> RunResult:
            async with gate:
                return await pipeline.run(*job)

        async with asyncio.TaskGroup() as tg:
            tasks = [tg.create_task(one(job)) for job in jobs]
        return [t.result() for t in tasks]
