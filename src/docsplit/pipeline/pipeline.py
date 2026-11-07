"""Build and run pipelines. The only place that knows the order and the conditions of stages."""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from docsplit import __version__
from docsplit.core.context import Context, InMemoryTracer, Limits, Tracer
from docsplit.core.metrics import Metrics
from docsplit.core.registry import Registry
from docsplit.core.stage import Stage
from docsplit.core.types import Checklist, Packet, State
from docsplit.pipeline.conditions import parse
from docsplit.pipeline.run_models import ResultStore, RunRecord, RunResult, StageReport
from docsplit.pipeline.spec import STEP_KINDS, PipelineSpec, StepSpec

log = logging.getLogger(__name__)

_NESTED_LISTS = {"stages": "optimizer"}
_NESTED_KINDS = {
    "llm": "llm",
    "inner": "detector",
    "base": "extractor",
    "engine": "ocr_engine",
}
_INITIAL = frozenset({"packet", "checklist"})


class PipelineConfigError(ValueError):
    pass


@dataclass
class _Step:
    spec: StepSpec
    stage: Stage
    when: Callable[[State], bool] | None


def _resolve(registry: Registry, params: dict[str, Any]) -> dict[str, Any]:
    """Instantiate nested components, e.g. ``llm: {use: fake_text}`` or ``inner: {...}``."""
    out: dict[str, Any] = {}
    for key, value in params.items():
        if isinstance(value, dict) and "use" in value and key in _NESTED_KINDS:
            out[key] = _make(registry, _NESTED_KINDS[key], value)
        elif isinstance(value, list) and key in _NESTED_LISTS:
            out[key] = [_make(registry, _NESTED_LISTS[key], item) for item in value]
        else:
            out[key] = value
    return out


def _make(registry: Registry, kind: str, spec: dict[str, Any]) -> Any:
    nested = dict(spec)
    name = nested.pop("use")
    return registry.create(kind, name, **_resolve(registry, nested))


class Pipeline:
    def __init__(
        self,
        *,
        spec: PipelineSpec,
        steps: list[_Step],
        limits: Limits,
        tracer_factory: Callable[[], Tracer],
        result_store: ResultStore | None = None,
    ) -> None:
        self.spec = spec
        self._steps = steps
        self.limits = limits
        self._tracer_factory = tracer_factory  # one tracer per run
        self._result_store = result_store

    @classmethod
    def build(
        cls,
        spec: PipelineSpec,
        registry: Registry,
        *,
        limits: Limits | None = None,
        tracer_factory: Callable[[], Tracer] = InMemoryTracer,
        result_store: ResultStore | None = None,
    ) -> Pipeline:
        steps: list[_Step] = []
        available = set(_INITIAL)
        for s in spec.steps:
            stage = registry.create(STEP_KINDS[s.step], s.use, **_resolve(registry, s.params))
            missing = stage.needs - available
            if missing:
                raise PipelineConfigError(f"{s.step}:{s.use} needs {sorted(missing)} but no earlier stage provides it")
            if s.when is None:  # a conditional stage may be skipped, so it guarantees nothing
                available |= stage.provides
            steps.append(_Step(spec=s, stage=stage, when=parse(s.when) if s.when else None))
        return cls(
            spec=spec,
            steps=steps,
            limits=limits or Limits(),
            tracer_factory=tracer_factory,
            result_store=result_store,
        )

    @classmethod
    def from_yaml(
        cls,
        path: Path,
        registry: Registry,
        *,
        limits: Limits | None = None,
        tracer_factory: Callable[[], Tracer] = InMemoryTracer,
        result_store: ResultStore | None = None,
    ) -> Pipeline:
        return cls.build(
            PipelineSpec.from_yaml(path),
            registry,
            limits=limits,
            tracer_factory=tracer_factory,
            result_store=result_store,
        )

    @property
    def name(self) -> str:
        return self.spec.name

    async def run(self, packet: Packet, checklist: Checklist) -> RunResult:
        ctx = Context(run_id=uuid.uuid4().hex, tracer=self._tracer_factory(), limits=self.limits)
        try:
            run = await self._execute(packet, checklist, ctx)
            return await self._persist(run, packet, checklist)
        finally:  # also on cancellation: temp files never outlive the run
            await asyncio.to_thread(ctx.run_cleanups)

    async def _persist(self, run: RunResult, packet: Packet, checklist: Checklist) -> RunResult:
        """Save the full record. A storage problem is logged; it never fails the run."""
        if self._result_store is None:
            return run
        record = RunRecord.build(
            run=run,
            packet=packet,
            checklist=checklist,
            spec=self.spec.jsonable(),
            docsplit_version=__version__,
        )
        try:
            location = await self._result_store.save(record)
        except Exception:
            log.exception("could not save the record of run %s", run.run_id)
            return run
        return run.model_copy(update={"record_path": location})

    async def _execute(self, packet: Packet, checklist: Checklist, ctx: Context) -> RunResult:
        tracer = ctx.tracer
        state = State(packet=packet, checklist=checklist)
        reports: list[StageReport] = []
        total = Metrics()
        status, error = "ok", None
        started = time.perf_counter()
        started_at = datetime.now(UTC).isoformat()

        async with tracer.span("pipeline", pipeline=self.name, packet=packet.id):
            for step in self._steps:
                label = f"{step.spec.step}:{step.spec.use}"
                if step.when is not None and not step.when(state):
                    reports.append(
                        StageReport(
                            name=step.spec.step,
                            use=step.spec.use,
                            skipped=True,
                            notes={"when": step.spec.when},
                        )
                    )
                    continue
                t0 = time.perf_counter()
                try:
                    async with tracer.span(label) as span:
                        out = await step.stage.run(state, ctx)
                        span.attrs.update(out.metrics.model_dump(exclude={"duration_s"}))
                except Exception as exc:
                    log.exception("stage %s failed (run %s)", label, ctx.run_id)
                    reports.append(
                        StageReport(
                            name=step.spec.step,
                            use=step.spec.use,
                            status="failed",
                            notes={"error": f"{type(exc).__name__}: {exc}"},
                        )
                    )
                    status, error = "failed", f"{label}: {type(exc).__name__}: {exc}"
                    break
                out.metrics.duration_s = time.perf_counter() - t0
                total += out.metrics
                reports.append(
                    StageReport(
                        name=step.spec.step,
                        use=step.spec.use,
                        metrics=out.metrics,
                        notes=out.notes,
                    )
                )
                state = state.model_copy(update=out.update)

        total.duration_s = time.perf_counter() - started  # wall clock, not the sum of stages
        return RunResult(
            run_id=ctx.run_id,
            pipeline=self.name,
            spec_digest=self.spec.digest(),
            status=status,
            error=error,
            result=state.result,
            stages=reports,
            total=total,
            spans=tracer.finished_spans(),
            started_at=started_at,
            finished_at=datetime.now(UTC).isoformat(),
        )
