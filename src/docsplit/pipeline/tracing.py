"""Choose tracing from the environment.

``DOCSPLIT_TRACING``: comma-separated, any of ``memory`` (spans kept in the run result and record; the default),
``otlp`` (export through OTLP; the endpoint and headers come from the standard ``OTEL_EXPORTER_OTLP_*`` variables) and
``console`` (print spans; for debugging). ``DOCSPLIT_TRACING_CONTENT`` is ``off`` (default) or ``on``: with ``off``
nothing that can hold document content is exported (see ``docsplit.otel.ContentRedactingExporter``).
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping, Sequence
from typing import TYPE_CHECKING

from docsplit.core.context import CompositeTracer, InMemoryTracer, Tracer

if TYPE_CHECKING:
    from opentelemetry.sdk.trace.export import SpanExporter

TRACING_ENV = "DOCSPLIT_TRACING"
CONTENT_ENV = "DOCSPLIT_TRACING_CONTENT"
_KNOWN = {"memory", "otlp", "console"}


class TracingConfigError(ValueError):
    pass


def parse_tokens(raw: str) -> list[str]:
    tokens = [t.strip().lower() for t in raw.split(",") if t.strip()] or ["memory"]
    unknown = sorted(set(tokens) - _KNOWN)
    if unknown:
        raise TracingConfigError(f"unknown {TRACING_ENV} value(s) {unknown}; expected any of {sorted(_KNOWN)}")
    return tokens


def setup_otel_provider(*, exporters: Sequence[SpanExporter], content: bool) -> None:
    """Install the global OpenTelemetry provider. Call once, before the first agent is created, so libraries that
    emit their own spans (Strands) use it. Exporters are wrapped to drop content unless ``content`` is True."""
    from opentelemetry import trace
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    from docsplit.otel import ContentRedactingExporter

    provider = TracerProvider(
        resource=Resource.create({"service.name": os.environ.get("OTEL_SERVICE_NAME", "docsplit")})
    )
    for exporter in exporters:
        provider.add_span_processor(BatchSpanProcessor(exporter if content else ContentRedactingExporter(exporter)))
    trace.set_tracer_provider(provider)


def tracer_factory_from_env(environ: Mapping[str, str] | None = None) -> Callable[[], Tracer]:
    """Build the per-run tracer factory described by the environment.

    Reads ``DOCSPLIT_TRACING`` (which tracers to use) and ``DOCSPLIT_TRACING_CONTENT`` (whether document content may
    be exported); see the module docstring for the accepted values.

    Side effect: if ``otlp`` or ``console`` is requested, the **global** OpenTelemetry provider is installed here
    (``setup_otel_provider``). OpenTelemetry allows that only once per process, so call this function once at
    start-up, before the first agent is created, and reuse the result. It needs the ``otel`` extra; without it the
    import fails only when ``otlp`` or ``console`` is asked for.

    The returned factory is called once per run and gives a fresh tracer each time, so spans of different runs never
    mix. What it returns depends on the tokens:

    - ``memory`` only (the default): an ``InMemoryTracer``. Nothing leaves the process.
    - ``otlp`` and/or ``console`` only: an ``OpenTelemetryTracer``. The run record then has no spans.
    - ``memory`` plus one of the others: a ``CompositeTracer`` that feeds both, so the record keeps its spans and the
      backend receives them too.

    Args:
        environ: variables to read instead of ``os.environ`` (useful in tests). The OpenTelemetry exporters still read
            ``OTEL_*`` from the real environment.

    Raises:
        TracingConfigError: ``DOCSPLIT_TRACING`` has an unknown value. Raised before anything is installed.
    """
    env = os.environ if environ is None else environ
    tokens = parse_tokens(env.get(TRACING_ENV, ""))
    content = env.get(CONTENT_ENV, "off").strip().lower() == "on"
    use_otel = bool({"otlp", "console"} & set(tokens))
    if use_otel:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.trace.export import ConsoleSpanExporter

        exporters: list[SpanExporter] = []
        if "otlp" in tokens:
            exporters.append(OTLPSpanExporter())
        if "console" in tokens:
            exporters.append(ConsoleSpanExporter())
        setup_otel_provider(exporters=exporters, content=content)

    def factory() -> Tracer:
        children: list[Tracer] = []
        if "memory" in tokens:
            children.append(InMemoryTracer())
        if use_otel:
            from docsplit.otel import OpenTelemetryTracer

            children.append(OpenTelemetryTracer())
        return children[0] if len(children) == 1 else CompositeTracer(children)

    return factory
