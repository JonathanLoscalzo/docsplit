"""Tests that touch the real OS / real libraries (no simulated adapters)."""

from __future__ import annotations

import sys
from pathlib import Path

import pypdfium2
import pytest

from docsplit.core import pdfium
from docsplit.core.context import Context, InMemoryTracer, Limits
from docsplit.core.types import Checklist, Packet, State
from docsplit.stages.extract import PdfiumExtractor, text_quality
from docsplit.stages.optimize import CommandOptimizer, exec_tool
from docsplit.stages.prompts import get_prompt


def make_pdf(path: Path, pages: int) -> Path:
    doc = pypdfium2.PdfDocument.new()
    for _ in range(pages):
        doc.new_page(100, 100)
    doc.save(str(path))
    doc.close()
    return path


def ctx() -> Context:
    return Context(run_id="t", tracer=InMemoryTracer(), limits=Limits())


async def test_exec_tool_statuses() -> None:
    assert await exec_tool(["definitely-not-a-binary-xyz"], 5) == "missing"
    assert await exec_tool([sys.executable, "-c", "pass"], 10) == "ok"
    assert await exec_tool([sys.executable, "-c", "raise SystemExit(3)"], 10) == "exit_3"
    assert await exec_tool([sys.executable, "-c", "import time; time.sleep(30)"], 0.3) == "timeout"


async def test_pdfium_extractor_reads_a_real_pdf(tmp_path: Path) -> None:
    pdf = make_pdf(tmp_path / "blank.pdf", pages=3)
    state = State(packet=Packet(id="p", uri=str(pdf), page_count=3), checklist=Checklist(items=[]))
    out = await PdfiumExtractor().run(state, ctx())
    texts = out.update["page_texts"]
    assert [t.number for t in texts] == [1, 2, 3]
    assert all(t.quality == 0.0 for t in texts)  # blank pages have no text layer
    assert out.metrics.pages == 3
    assert pdfium.page_count(pdf) == 3


async def test_pdfium_is_safe_under_concurrent_calls(tmp_path: Path) -> None:
    import asyncio

    pdf = make_pdf(tmp_path / "many.pdf", pages=5)
    counts = await asyncio.gather(*(asyncio.to_thread(pdfium.page_count, pdf) for _ in range(16)))
    assert set(counts) == {5}


async def test_command_optimizer_checks_pages_with_pdfium(tmp_path: Path) -> None:
    src = make_pdf(tmp_path / "in.pdf", pages=3)

    async def drops_a_page(argv: list[str], limit: float) -> str:
        # a "tool" that writes a smaller file with one page less
        make_pdf(Path(argv[-1]), pages=2)
        return "ok"

    # make the source big enough that the 2-page output counts as "smaller"
    src.write_bytes(src.read_bytes() + b"\n" * 5000)
    opt = CommandOptimizer(command=["t", "{input}", "{output}"], runner=drops_a_page, check_pages=True)
    state = State(
        packet=Packet(id="p", uri=str(src), page_count=3, size_bytes=src.stat().st_size),
        checklist=Checklist(items=[]),
    )
    out = await opt.run(state, ctx())
    assert out.notes["status"] == "page_mismatch"
    assert [p.name for p in tmp_path.iterdir()] == ["in.pdf"]  # the bad output was removed


def test_text_quality_and_prompts() -> None:
    assert text_quality("") == 0.0
    assert text_quality("hello world") == 1.0
    assert text_quality("héllo") < 1.0
    with pytest.raises(ValueError, match="available"):
        get_prompt("v999")


def test_render_pages_returns_images(tmp_path: Path) -> None:
    pdf = make_pdf(tmp_path / "r.pdf", pages=3)
    png = pdfium.render_pages(pdf, [1, 3], scale=0.5)
    jpg = pdfium.render_pages(pdf, [2], scale=0.5, fmt="jpeg")
    assert len(png) == 2 and png[0].startswith(b"\x89PNG")
    assert jpg[0].startswith(b"\xff\xd8")
    with pytest.raises(ValueError, match="unsupported"):
        pdfium.render_pages(pdf, [1], fmt="gif")
