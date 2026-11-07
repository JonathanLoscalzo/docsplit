from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any, ClassVar

from docsplit.core.context import Context, Span
from docsplit.core.registry import Registry
from docsplit.core.stage import StageResult
from docsplit.core.types import Checklist, Packet, State
from docsplit.harness.dataset import GoldenCase
from docsplit.pipeline.defaults import default_registry
from docsplit.pipeline.pipeline import Pipeline
from docsplit.pipeline.spec import PipelineSpec


class RecordingTracer:
    """A stand-in for a backend adapter (OpenTelemetry, Langfuse...)."""

    def __init__(self) -> None:
        self.exported: list[tuple[str, dict[str, Any]]] = []
        self._next_id = 0

    @asynccontextmanager
    async def span(self, name: str, **attrs: Any) -> AsyncGenerator[Span, None]:
        span = Span(id=self._next_id, name=name, parent=None, start=0.0, attrs=dict(attrs))
        self._next_id += 1
        try:
            yield span
        finally:  # a real adapter ships span.attrs to its backend here
            self.exported.append((name, dict(span.attrs)))

    def finished_spans(self) -> list[dict[str, Any]]:
        return []


async def test_a_custom_tracer_receives_spans_with_stage_metrics(registry: Registry, cases: list[GoldenCase]) -> None:
    tracers: list[RecordingTracer] = []

    def factory() -> RecordingTracer:
        tracers.append(RecordingTracer())
        return tracers[-1]

    spec = PipelineSpec.from_dict(
        {
            "name": "traced",
            "stages": [
                {"extract": {"use": "inline"}},
                {"detect": {"use": "ocr_llm", "llm": {"use": "fake_text"}}},
            ],
        }
    )
    pipe = Pipeline.build(spec, registry, tracer_factory=factory)
    case = cases[0]
    run = await pipe.run(case.packet, case.checklist)

    assert len(tracers) == 1  # one tracer per run
    exported = dict(tracers[0].exported)
    assert {"pipeline", "extract:inline", "detect:ocr_llm"} <= exported.keys()
    assert exported["detect:ocr_llm"]["tokens_in"] > 0  # metrics are copied into the span
    assert run.spans == []  # this adapter ships spans elsewhere


class Probe:
    """Records what it sees in the state, to show how data travels between stages."""

    name, version = "probe", "1"
    needs: frozenset[str] = frozenset({"packet"})
    provides: frozenset[str] = frozenset()
    seen: ClassVar[list[tuple[str, int]]] = []

    async def run(self, state: State, ctx: Context) -> StageResult:
        Probe.seen.append((state.packet.uri, state.packet.size_bytes))
        return StageResult()


async def test_a_stage_update_is_what_the_next_stage_reads() -> None:
    reg = default_registry()
    reg.register("validator", "probe", Probe)
    spec = PipelineSpec.from_dict(
        {
            "stages": [
                {"optimize": {"use": "fake_shrink", "ratio": 0.5}},
                {"validate": {"use": "probe"}},
            ]
        }
    )
    Probe.seen.clear()
    packet = Packet(id="p", uri="mem://p", page_count=1, size_bytes=1000)
    await Pipeline.build(spec, reg).run(packet, Checklist(items=[]))
    assert Probe.seen == [("mem://p", 500)]  # optimize returned update={"packet": ...}
