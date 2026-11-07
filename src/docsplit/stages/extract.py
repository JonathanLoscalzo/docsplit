"""Text extraction stages: text layer first, OCR only where the text layer is poor."""

from __future__ import annotations

import asyncio
import string

from docsplit.core import pdfium
from docsplit.core.context import Context
from docsplit.core.llm import OcrEngine
from docsplit.core.metrics import Metrics
from docsplit.core.stage import Stage, StageResult
from docsplit.core.types import PageText, State

_PRINTABLE = set(string.printable)


def text_quality(text: str) -> float:
    """Cheap proxy: share of printable characters, 0 for empty pages. Replace per corpus."""
    if not text.strip():
        return 0.0
    return sum(c in _PRINTABLE for c in text) / len(text)


class InlineExtractor:
    """Reads page texts already attached to ``packet.meta['pages']`` (tests, demos, caches)."""

    name = "inline"
    version = "1"
    needs: frozenset[str] = frozenset({"packet"})
    provides: frozenset[str] = frozenset({"page_texts"})

    async def run(self, state: State, ctx: Context) -> StageResult:
        pages = state.packet.meta.get("pages", [])
        texts = [
            PageText(
                number=p["number"],
                text=p.get("text", ""),
                quality=p.get("text_quality", 1.0),
            )
            for p in pages
        ]
        return StageResult(update={"page_texts": texts}, metrics=Metrics(pages=len(texts)))


class PdfiumExtractor:
    """Text layer via pypdfium2 (optional extra ``pdf``). Blocking, so it runs in a thread."""

    name = "pdfium"
    version = "1"
    needs: frozenset[str] = frozenset({"packet"})
    provides: frozenset[str] = frozenset({"page_texts"})

    async def run(self, state: State, ctx: Context) -> StageResult:
        async with ctx.limits("cpu"):
            raw = await asyncio.to_thread(pdfium.read_page_texts, state.packet.uri)
        texts = [PageText(number=i, text=text, quality=text_quality(text)) for i, text in enumerate(raw, start=1)]
        return StageResult(update={"page_texts": texts}, metrics=Metrics(pages=len(texts)))


class OcrFallbackExtractor:
    """Runs a base extractor, then OCRs only the pages whose quality is below a threshold."""

    name = "ocr_fallback"
    version = "1"

    def __init__(self, *, base: Stage, engine: OcrEngine, min_quality: float = 0.6) -> None:
        self.base = base
        self.engine = engine
        self.min_quality = min_quality
        self.needs = base.needs
        self.provides = frozenset({"page_texts"})

    async def run(self, state: State, ctx: Context) -> StageResult:
        base_result = await self.base.run(state, ctx)
        texts: list[PageText] = list(base_result.update["page_texts"])
        weak = [t.number for t in texts if t.quality < self.min_quality]

        async def read(number: int) -> PageText:
            async with ctx.limits("cpu"), ctx.tracer.span("ocr.read", page=number):
                return await self.engine.read(state.packet, number)

        async with asyncio.TaskGroup() as tg:
            tasks = {n: tg.create_task(read(n)) for n in weak}
        fixed = {n: t.result() for n, t in tasks.items()}
        merged = [fixed.get(t.number, t) for t in texts]
        return StageResult(
            update={"page_texts": merged},
            metrics=base_result.metrics,  # pages read once; OCR'd pages are listed in notes
            notes={"ocr_pages": weak},
        )
