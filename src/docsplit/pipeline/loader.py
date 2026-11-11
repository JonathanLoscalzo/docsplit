"""Load every ``*.yaml`` pipeline in a directory."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from docsplit.core.context import InMemoryTracer, Limits, Tracer
from docsplit.core.registry import Registry
from docsplit.pipeline.pipeline import Pipeline
from docsplit.pipeline.run_models import ResultStore


def load_pipelines(
    directory: Path,
    registry: Registry,
    *,
    limits: Limits | None = None,
    result_store: ResultStore | None = None,
    tracer_factory: Callable[[], Tracer] = InMemoryTracer,
) -> dict[str, Pipeline]:
    shared = limits or Limits()
    pipelines: dict[str, Pipeline] = {}
    for path in sorted(directory.glob("*.yaml")):
        pipe = Pipeline.from_yaml(
            path, registry, limits=shared, result_store=result_store, tracer_factory=tracer_factory
        )
        pipelines[pipe.name] = pipe
    return pipelines
