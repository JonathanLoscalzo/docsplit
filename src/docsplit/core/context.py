"""Run context: tracing and shared concurrency limits."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncGenerator, Callable
from contextlib import AbstractAsyncContextManager, AsyncExitStack, asynccontextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol


@dataclass
class Span:
    id: int
    name: str
    parent: int | None
    start: float
    end: float | None = None
    attrs: dict[str, Any] = field(default_factory=dict)
    error: str | None = None

    @property
    def duration_s(self) -> float:
        return 0.0 if self.end is None else self.end - self.start


class Tracer(Protocol):
    """Tracing port. A backend adapter (OpenTelemetry, Langfuse...) implements these two methods.

    ``span`` must yield a ``Span`` and read ``span.attrs`` when it exits: the pipeline adds the
    stage metrics there after the stage ran. ``finished_spans`` is what ends up in
    ``RunResult.spans``; adapters that ship spans elsewhere can return an empty list.
    """

    def span(self, name: str, **attrs: Any) -> AbstractAsyncContextManager[Span]: ...

    def finished_spans(self) -> list[dict[str, Any]]: ...


class InMemoryTracer:
    def __init__(self) -> None:
        self.spans: list[Span] = []
        self._current: ContextVar[int | None] = ContextVar("docsplit_span", default=None)

    @asynccontextmanager
    async def span(self, name: str, **attrs: Any) -> AsyncGenerator[Span, None]:
        span = Span(
            id=len(self.spans),
            name=name,
            parent=self._current.get(),
            start=time.perf_counter(),
            attrs=dict(attrs),
        )
        self.spans.append(span)
        token = self._current.set(span.id)
        try:
            yield span
        except BaseException as exc:
            span.error = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            span.end = time.perf_counter()
            self._current.reset(token)

    def finished_spans(self) -> list[dict[str, Any]]:
        return [asdict(s) for s in self.spans]


class CompositeTracer:
    """Fans every span out to several tracers (e.g. in-memory for the saved record + OpenTelemetry).

    The caller gets one ``Span``; whatever it adds to ``span.attrs`` (the pipeline adds the stage metrics) is copied to
    each child span just before the children close. ``finished_spans`` is the concatenation of the children's.
    """

    def __init__(self, tracers: list[Tracer]) -> None:
        self.tracers = tracers

    @asynccontextmanager
    async def span(self, name: str, **attrs: Any) -> AsyncGenerator[Span, None]:
        async with AsyncExitStack() as stack:
            children = [await stack.enter_async_context(t.span(name, **attrs)) for t in self.tracers]
            span = Span(id=0, name=name, parent=None, start=time.perf_counter(), attrs=dict(attrs))
            try:
                yield span
            except BaseException as exc:
                span.error = f"{type(exc).__name__}: {exc}"
                raise
            finally:
                span.end = time.perf_counter()
                for child in children:
                    child.attrs.update(span.attrs)

    def finished_spans(self) -> list[dict[str, Any]]:
        return [s for tracer in self.tracers for s in tracer.finished_spans()]


class Limits:
    """Named semaphores shared by every run of a pipeline (LLM calls, CPU work, I/O)."""

    def __init__(self, *, llm: int = 4, cpu: int = 2, io: int = 8) -> None:
        self._sems = {
            "llm": asyncio.Semaphore(llm),
            "cpu": asyncio.Semaphore(cpu),
            "io": asyncio.Semaphore(io),
        }

    def __call__(self, name: str) -> asyncio.Semaphore:
        return self._sems[name]


log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Context:
    run_id: str
    tracer: Tracer
    limits: Limits
    cleanups: list[Callable[[], None]] = field(default_factory=list)

    def on_cleanup(self, fn: Callable[[], None]) -> None:
        """Register blocking cleanup (e.g. delete a temp dir); runs after the pipeline run."""
        self.cleanups.append(fn)

    def run_cleanups(self) -> None:
        """Run cleanups in reverse order; one failing never stops the rest."""
        while self.cleanups:
            fn = self.cleanups.pop()
            try:
                fn()
            except Exception:
                log.exception("cleanup failed (run %s)", self.run_id)
