"""Deterministic, SIMULATED components for demos and tests. Costs and tokens are made up.

They mimic the *shape* of the trade-off (vision reads scans, text depends on text quality), not
any real model. Replace them with adapters for a real provider in your own deployment.
"""

from __future__ import annotations

import re
from itertools import groupby

from docsplit.core.context import Context
from docsplit.core.llm import LLMRequest, LLMResponse
from docsplit.core.metrics import Metrics
from docsplit.core.stage import StageResult
from docsplit.core.types import Packet, PageText, State

_PAGE_RE = re.compile(r"\[page (\d+)\] \(quality ([0-9.]+)\)\n(.*?)(?=\n\[page \d+\]|\Z)", re.S)
_TITLE_RE = re.compile(r"TITLE: (\w+)")
_ITEM_RE = re.compile(r"^- (\w+):", re.M)


def _split_from_labels(labels: dict[int, tuple[str | None, str]], valid: set[str]) -> dict:
    """Group contiguous pages with the same known label; everything else is unmatched."""
    documents: list[dict] = []
    unmatched: list[dict] = []
    for label, run in groupby(sorted(labels), key=lambda n: labels[n][0]):
        pages = list(run)
        if label in valid:
            documents.append({"item_id": label, "page_start": pages[0], "page_end": pages[-1]})
        else:
            reason = labels[pages[0]][1]
            unmatched.append({"page_start": pages[0], "page_end": pages[-1], "reason": reason})
    return {"documents": documents, "unmatched": unmatched}


class FakeTextLLM:
    """Reads ``TITLE: X`` markers from page texts; unreadable pages (low quality) go unmatched."""

    async def complete(self, request: LLMRequest) -> LLMResponse:
        valid = set(_ITEM_RE.findall(request.user))
        labels: dict[int, tuple[str | None, str]] = {}
        for number, quality, text in _PAGE_RE.findall(request.user):
            match = _TITLE_RE.search(text)
            if float(quality) < 0.5 or match is None:
                labels[int(number)] = (None, "unreadable")
            else:
                labels[int(number)] = (match.group(1), "not in checklist")
        tokens_in = (len(request.system) + len(request.user)) // 4
        data = _split_from_labels(labels, valid)
        tokens_out = 20 + 15 * len(data["documents"])
        return LLMResponse(
            data=data,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_usd=tokens_in * 1e-7 + tokens_out * 4e-7,
            model="fake-text-1",
        )


class FakeVisionLLM:
    """Reads the true label of each attached page from ``context['meta']`` (an oracle)."""

    async def complete(self, request: LLMRequest) -> LLMResponse:
        valid = set(_ITEM_RE.findall(request.user))
        pages = {p["number"]: p for p in request.context["meta"]["pages"]}
        labels = {n: (pages[n].get("image_label"), "not in checklist") for n in request.pages if n in pages}
        tokens_in = 200 + 258 * len(request.pages)
        data = _split_from_labels(labels, valid)
        tokens_out = 20 + 15 * len(data["documents"])
        return LLMResponse(
            data=data,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_usd=tokens_in * 5e-7 + tokens_out * 2e-6,
            model="fake-vision-1",
        )


class FakeOcrEngine:
    """Returns the clean text stored in ``meta['pages'][i]['ocr_text']`` when present."""

    async def read(self, packet: Packet, number: int) -> PageText:
        page = next(p for p in packet.meta["pages"] if p["number"] == number)
        text = page.get("ocr_text", page.get("text", ""))
        return PageText(number=number, text=text, quality=0.9, source="ocr")


class FakeShrinkOptimizer:
    """Pretends to compress the packet by ``ratio`` (no file is touched)."""

    name = "fake_shrink"
    version = "1"
    needs: frozenset[str] = frozenset({"packet"})
    provides: frozenset[str] = frozenset({"packet"})

    def __init__(self, *, ratio: float = 0.6) -> None:
        self.ratio = ratio

    async def run(self, state: State, ctx: Context) -> StageResult:
        packet = state.packet
        new_size = int(packet.size_bytes * self.ratio)
        return StageResult(
            update={"packet": packet.model_copy(update={"size_bytes": new_size})},
            metrics=Metrics(bytes_in=packet.size_bytes, bytes_out=new_size),
            notes={"status": "ok"},
        )
