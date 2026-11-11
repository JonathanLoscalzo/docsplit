"""OpenTelemetry adapter for the ``Tracer`` port, plus a filter that keeps document content out of exports.

Install the extra ``otel``. Our spans carry ``docsplit.*`` attributes (stage metrics, never content). Libraries that
emit their own spans (Strands does) nest under the current docsplit span because OpenTelemetry propagates context.
Those foreign spans may carry prompts and model output: use ``ContentRedactingExporter`` (the default in
``docsplit.pipeline.tracing``) unless you really want content in your tracing backend.
"""

from __future__ import annotations

import itertools
import json
import time
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult
from opentelemetry.trace import Status

from docsplit.core.context import Span

ATTRIBUTE_PREFIX = "docsplit."

# Attribute names (prefixes) that can hold document text, images or model output.
_CONTENT_PREFIXES = (
    "gen_ai.prompt",
    "gen_ai.completion",
    "gen_ai.input.",
    "gen_ai.output.",
    "gen_ai.system_instructions",
    "gen_ai.tool.call.arguments",
    "gen_ai.tool.call.result",
)


def _attribute(value: Any) -> Any:
    """OpenTelemetry accepts primitives and homogeneous lists of primitives; anything else becomes JSON text."""
    if isinstance(value, bool | int | float | str):
        return value
    if isinstance(value, list | tuple) and all(isinstance(v, bool | int | float | str) for v in value):
        return list(value) or ""
    return json.dumps(value, default=str)


def _attributes(attrs: dict[str, Any]) -> dict[str, Any]:
    return {f"{ATTRIBUTE_PREFIX}{k}": _attribute(v) for k, v in attrs.items() if v is not None}


class OpenTelemetryTracer:
    """Creates one OpenTelemetry span per docsplit span, nested through the current OpenTelemetry context."""

    def __init__(self, *, otel_tracer: trace.Tracer | None = None) -> None:
        self._tracer = otel_tracer or trace.get_tracer("docsplit")
        self._ids = itertools.count()

    @asynccontextmanager
    async def span(self, name: str, **attrs: Any) -> AsyncGenerator[Span, None]:
        span = Span(id=next(self._ids), name=name, parent=None, start=time.perf_counter(), attrs=dict(attrs))
        with self._tracer.start_as_current_span(name, attributes=_attributes(attrs)) as otel_span:
            try:
                yield span
            except BaseException as exc:  # recorded on the OpenTelemetry span by the context manager too
                span.error = f"{type(exc).__name__}: {exc}"
                raise
            finally:
                span.end = time.perf_counter()
                otel_span.set_attributes(_attributes(span.attrs))  # includes the metrics added by the pipeline

    def finished_spans(self) -> list[dict[str, Any]]:
        return []  # spans were exported, not kept


def _redact(span: ReadableSpan) -> ReadableSpan:
    attributes = {k: v for k, v in (span.attributes or {}).items() if not k.startswith(_CONTENT_PREFIXES)}
    return ReadableSpan(
        name=span.name,
        context=span.context,
        parent=span.parent,
        resource=span.resource,
        attributes=attributes,
        events=(),  # message content and exception texts travel as events
        links=span.links,
        kind=span.kind,
        status=Status(span.status.status_code),  # drop the description: error texts may quote content
        start_time=span.start_time,
        end_time=span.end_time,
        instrumentation_scope=span.instrumentation_scope,
    )


class ContentRedactingExporter(SpanExporter):
    """Wraps an exporter and removes everything that could contain document content before export.

    Removed: all span events (prompts, model output and exception messages are events), attributes that hold messages
    or tool arguments/results, and the status description. Kept: names, timings, parent/child links, token usage,
    model names and the ``docsplit.*`` metrics.
    """

    def __init__(self, inner: SpanExporter) -> None:
        self._inner = inner

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        return self._inner.export([_redact(s) for s in spans])

    def shutdown(self) -> None:
        self._inner.shutdown()

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return self._inner.force_flush(timeout_millis)
