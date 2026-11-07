"""Detection stages: where the packet is actually split."""

from __future__ import annotations

import asyncio

from docsplit.core.context import Context
from docsplit.core.llm import LLM, LLMRequest
from docsplit.core.metrics import Metrics
from docsplit.core.stage import Stage, StageResult
from docsplit.core.types import Checklist, DocSpan, PageText, SplitResult, State
from docsplit.stages._common import ask_split, merge_boundaries
from docsplit.stages.prompts import get_prompt


def _window(state: State) -> tuple[int, int]:
    return state.window or (1, state.packet.page_count)


def _checklist_block(checklist: Checklist) -> str:
    return "Checklist:\n" + "\n".join(f"- {i.id}: {i.name}" for i in checklist.items)


class OcrLlmDetector:
    """Text-only detection: page texts with global page markers go to a text LLM."""

    name = "ocr_llm"
    version = "1"
    needs: frozenset[str] = frozenset({"packet", "checklist", "page_texts"})
    provides: frozenset[str] = frozenset({"result"})

    def __init__(
        self,
        *,
        llm: LLM,
        prompt: str = "v1",
        attempts: int = 2,
        max_chars_per_page: int = 1500,
    ) -> None:
        self.llm = llm
        self.prompt = prompt
        self.attempts = attempts
        self.max_chars = max_chars_per_page

    async def run(self, state: State, ctx: Context) -> StageResult:
        start, end = _window(state)
        pages = [t for t in (state.page_texts or []) if start <= t.number <= end]
        request = LLMRequest(
            system=get_prompt(self.prompt),
            user=_checklist_block(state.checklist) + "\n\n" + self._pages_block(pages),
        )
        result, metrics = await ask_split(llm=self.llm, request=request, ctx=ctx, attempts=self.attempts)
        metrics.pages = len(pages)
        return StageResult(update={"result": result}, metrics=metrics)

    def _pages_block(self, pages: list[PageText]) -> str:
        return "\n".join(f"[page {p.number}] (quality {p.quality:.2f})\n{p.text[: self.max_chars]}" for p in pages)


class MultimodalDetector:
    """Vision detection: the pages themselves are attached to a multimodal LLM."""

    name = "multimodal"
    version = "1"
    needs: frozenset[str] = frozenset({"packet", "checklist"})
    provides: frozenset[str] = frozenset({"result"})

    def __init__(self, *, llm: LLM, prompt: str = "v1", attempts: int = 2) -> None:
        self.llm = llm
        self.prompt = prompt
        self.attempts = attempts

    async def run(self, state: State, ctx: Context) -> StageResult:
        start, end = _window(state)
        numbers = list(range(start, end + 1))
        request = LLMRequest(
            system=get_prompt(self.prompt),
            user=_checklist_block(state.checklist) + f"\n\nPages {start}-{end} are attached.",
            pages=numbers,
            packet_uri=state.packet.uri,
            context={"meta": state.packet.meta},
        )
        result, metrics = await ask_split(llm=self.llm, request=request, ctx=ctx, attempts=self.attempts)
        metrics.pages = len(numbers)
        return StageResult(update={"result": result}, metrics=metrics)


class ChunkedDetector:
    """Decorator: splits a long packet into windows, runs ``inner`` concurrently, merges edges."""

    name = "chunked"
    version = "1"

    def __init__(self, *, inner: Stage, chunk_size: int = 50) -> None:
        if chunk_size < 1:
            raise ValueError("chunk_size must be >= 1")
        self.inner = inner
        self.chunk_size = chunk_size
        self.needs = inner.needs
        self.provides = inner.provides

    async def run(self, state: State, ctx: Context) -> StageResult:
        total = state.packet.page_count
        if total <= self.chunk_size:
            return await self.inner.run(state, ctx)

        windows = [(s, min(s + self.chunk_size - 1, total)) for s in range(1, total + 1, self.chunk_size)]
        results: list[StageResult | None] = [None] * len(windows)

        async def one(index: int, window: tuple[int, int]) -> None:
            sub = state.model_copy(update={"window": window})
            async with ctx.tracer.span("chunk", start=window[0], end=window[1]):
                results[index] = await self.inner.run(sub, ctx)

        async with asyncio.TaskGroup() as tg:
            for i, w in enumerate(windows):
                tg.create_task(one(i, w))

        done = [r for r in results if r is not None]
        docs: list[DocSpan] = []
        unmatched = []
        metrics = Metrics()
        for r in done:
            split: SplitResult = r.update["result"]
            docs += split.documents
            unmatched += split.unmatched
            metrics += r.metrics
        merged = SplitResult(documents=merge_boundaries(docs), unmatched=unmatched)
        return StageResult(update={"result": merged}, metrics=metrics, notes={"chunks": len(windows)})
