from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from docsplit.core.context import CompositeTracer, InMemoryTracer, Span
from docsplit.harness.dataset import GoldenCase
from docsplit.otel import ContentRedactingExporter, OpenTelemetryTracer
from docsplit.pipeline.defaults import default_registry
from docsplit.pipeline.pipeline import Pipeline
from docsplit.pipeline.spec import PipelineSpec
from docsplit.pipeline.tracing import TracingConfigError, parse_tokens, tracer_factory_from_env


def attrs_of(span: Any) -> dict[str, Any]:
    return dict(span.attributes or {})


def own_id(span: Any) -> int:
    return span.get_span_context().span_id


def parent_id(span: Any) -> int | None:
    return span.parent.span_id if span.parent else None


def provider_with(exporter: InMemorySpanExporter, *, redact: bool = False) -> TracerProvider:
    provider = TracerProvider()
    sink = ContentRedactingExporter(exporter) if redact else exporter
    provider.add_span_processor(SimpleSpanProcessor(sink))
    return provider


# ---- A) the LLM span carries the model and the tokens


async def test_the_llm_span_carries_model_and_tokens(pipelines: dict[str, Pipeline], cases: list[GoldenCase]) -> None:
    run = await pipelines["ocr_llm"].run(cases[0].packet, cases[0].checklist)
    llm_spans = [s for s in run.spans if s["name"] == "llm.complete"]
    assert llm_spans, "no llm.complete span recorded"
    attrs = llm_spans[0]["attrs"]
    assert attrs["model"] == "fake-text-1" and attrs["tokens_in"] > 0 and attrs["tokens_out"] > 0


# ---- composite tracer


class Recorder:
    def __init__(self) -> None:
        self.closed: list[tuple[str, dict[str, Any], str | None]] = []

    @asynccontextmanager
    async def span(self, name: str, **attrs: Any) -> AsyncGenerator[Span, None]:
        span = Span(id=0, name=name, parent=None, start=0.0, attrs=dict(attrs))
        try:
            yield span
        except BaseException as exc:
            span.error = type(exc).__name__
            raise
        finally:
            self.closed.append((name, dict(span.attrs), span.error))

    def finished_spans(self) -> list[dict[str, Any]]:
        return [{"name": n} for n, _, _ in self.closed]


async def test_composite_copies_late_attributes_and_errors_to_every_child() -> None:
    a, b = Recorder(), Recorder()
    tracer = CompositeTracer([a, b])
    async with tracer.span("stage", x=1) as span:
        span.attrs["tokens_in"] = 7  # added by the caller after the work, like the pipeline does
    with pytest.raises(RuntimeError):
        async with tracer.span("boom"):
            raise RuntimeError("kaput")
    for child in (a, b):
        assert child.closed[0] == ("stage", {"x": 1, "tokens_in": 7}, None)
        assert child.closed[1][0] == "boom" and child.closed[1][2] == "RuntimeError"
    assert [s["name"] for s in tracer.finished_spans()] == ["stage", "boom", "stage", "boom"]


async def test_composite_with_in_memory_keeps_the_record_spans() -> None:
    memory = InMemoryTracer()
    tracer = CompositeTracer([memory, Recorder()])
    async with tracer.span("outer"), tracer.span("inner"):
        pass
    names = [s["name"] for s in tracer.finished_spans() if "attrs" in s]
    assert names == ["outer", "inner"]
    assert memory.spans[1].parent == memory.spans[0].id  # nesting survives the fan-out


# ---- OpenTelemetry adapter


async def test_otel_adapter_nests_spans_and_adds_the_stage_metrics(cases: list[GoldenCase]) -> None:
    exporter = InMemorySpanExporter()
    provider = provider_with(exporter)
    spec = PipelineSpec.from_dict(
        {
            "name": "otel",
            "stages": [{"extract": {"use": "inline"}}, {"detect": {"use": "ocr_llm", "llm": {"use": "fake_text"}}}],
        }
    )
    pipeline = Pipeline.build(
        spec, default_registry(), tracer_factory=lambda: OpenTelemetryTracer(otel_tracer=provider.get_tracer("t"))
    )
    run = await pipeline.run(cases[0].packet, cases[0].checklist)
    assert run.spans == []  # exported, not kept

    spans = {s.name: s for s in exporter.get_finished_spans()}
    assert {"pipeline", "extract:inline", "detect:ocr_llm", "llm.complete"} <= spans.keys()
    assert parent_id(spans["detect:ocr_llm"]) == own_id(spans["pipeline"])
    assert parent_id(spans["llm.complete"]) == own_id(spans["detect:ocr_llm"])
    attrs = attrs_of(spans["detect:ocr_llm"])
    assert attrs["docsplit.tokens_in"] > 0 and list(attrs["docsplit.models"]) == ["fake-text-1"]
    assert all(k.startswith("docsplit.") for k in attrs_of(spans["llm.complete"]))
    assert attrs_of(spans["llm.complete"])["docsplit.model"] == "fake-text-1"


async def test_otel_adapter_marks_failures() -> None:
    exporter = InMemorySpanExporter()
    tracer = OpenTelemetryTracer(otel_tracer=provider_with(exporter).get_tracer("t"))
    with pytest.raises(ValueError):
        async with tracer.span("bad"):
            raise ValueError("nope")
    (span,) = exporter.get_finished_spans()
    assert span.status.status_code.name == "ERROR"


# ---- content filter


def test_the_redacting_exporter_drops_content_but_keeps_usage_and_structure() -> None:
    exporter = InMemorySpanExporter()
    provider = provider_with(exporter, redact=True)
    tracer = provider.get_tracer("t")
    with tracer.start_as_current_span("chat") as span:
        span.set_attribute("gen_ai.usage.input_tokens", 11)
        span.set_attribute("gen_ai.input.messages", "SECRET PAGE TEXT")
        span.set_attribute("gen_ai.tool.call.result", "SECRET ANSWER")
        span.set_attribute("docsplit.model", "m")
        span.add_event("gen_ai.user.message", {"content": "SECRET PAGE TEXT"})
        span.record_exception(ValueError("SECRET in message"))
    (done,) = exporter.get_finished_spans()
    assert done.events == ()
    kept = attrs_of(done)
    assert kept["gen_ai.usage.input_tokens"] == 11 and kept["docsplit.model"] == "m"
    assert not any(k.startswith(("gen_ai.input", "gen_ai.tool.call.result")) for k in kept)
    assert "SECRET" not in repr(kept) and "SECRET" not in repr(done.status)


# ---- configuration from the environment


def test_tracing_tokens_are_validated() -> None:
    assert parse_tokens("") == ["memory"]
    assert parse_tokens("Memory, OTLP") == ["memory", "otlp"]
    with pytest.raises(TracingConfigError, match="langfuse"):
        parse_tokens("memory,langfuse")


def test_default_environment_keeps_spans_in_memory_only() -> None:
    assert isinstance(tracer_factory_from_env({})(), InMemoryTracer)


def test_a_misspelled_tracing_setting_gives_a_clear_cli_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from docsplit.clients.cli import main

    monkeypatch.setenv("DOCSPLIT_TRACING", "memory,langfuse")
    assert main(["eval", "x.yaml", "--dataset", "x.json"]) == 2
    err = capsys.readouterr().err
    assert "DOCSPLIT_TRACING" in err and "langfuse" in err and "Traceback" not in err


def test_default_tracing_does_not_need_the_otel_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without the `otel` extra installed, memory tracing (the default) must still work."""
    import sys

    from docsplit.pipeline.tracing import tracer_factory_from_env

    monkeypatch.setitem(sys.modules, "docsplit.otel", None)  # `import docsplit.otel` now raises ImportError
    assert tracer_factory_from_env({})() is not None
