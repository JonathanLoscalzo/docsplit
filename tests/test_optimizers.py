from __future__ import annotations

import shutil
from pathlib import Path

import pypdfium2
import pytest

from docsplit.core.context import Context, InMemoryTracer, Limits
from docsplit.core.stage import StageResult
from docsplit.core.types import Checklist, Packet, State
from docsplit.pipeline.defaults import default_registry
from docsplit.pipeline.pipeline import Pipeline
from docsplit.pipeline.spec import PipelineSpec
from docsplit.stages.optimize import ChainOptimizer, PdfcpuOptimizer, QpdfOptimizer


def ctx() -> Context:
    return Context(run_id="t", tracer=InMemoryTracer(), limits=Limits())


def make_pdf(path: Path, pages: int = 40) -> Path:
    doc = pypdfium2.PdfDocument.new()
    for _ in range(pages):
        doc.new_page(612, 792)
    doc.save(str(path))
    doc.close()
    return path


def state_for(path: Path, pages: int = 40) -> State:
    packet = Packet(id="p", uri=str(path), page_count=pages, size_bytes=path.stat().st_size)
    return State(packet=packet, checklist=Checklist(items=[]))


@pytest.mark.skipif(shutil.which("qpdf") is None, reason="qpdf not installed")
async def test_qpdf_preset_really_shrinks_and_cleans_up(tmp_path: Path) -> None:
    src = make_pdf(tmp_path / "in.pdf")
    context = ctx()
    out = await QpdfOptimizer().run(state_for(src), context)
    assert out.notes["status"] == "ok"
    optimized = Path(out.update["packet"].uri)
    assert optimized.stat().st_size < src.stat().st_size
    assert optimized.parent != tmp_path
    context.run_cleanups()
    assert not optimized.exists()


async def test_pdfcpu_preset_reports_missing_binary(tmp_path: Path) -> None:
    src = make_pdf(tmp_path / "in.pdf", pages=3)
    out = await PdfcpuOptimizer(binary="definitely-not-pdfcpu").run(state_for(src, 3), ctx())
    assert out.notes["status"] == "missing" and "packet" not in out.update


class FakeStage:
    """Optimizer stand-in that 'produces' a packet of a given size (or fails)."""

    version = "1"
    needs: frozenset[str] = frozenset({"packet"})
    provides: frozenset[str] = frozenset({"packet"})

    def __init__(self, name: str, size: int | None) -> None:
        self.name, self.size, self.calls = name, size, 0

    async def run(self, state: State, ctx: Context) -> StageResult:
        self.calls += 1
        if self.size is None:
            return StageResult(notes={"status": "missing"})
        packet = state.packet.model_copy(update={"size_bytes": self.size})
        return StageResult(update={"packet": packet}, notes={"status": "ok"})


async def test_chain_keeps_the_smallest_result(tmp_path: Path) -> None:
    st = state_for(make_pdf(tmp_path / "in.pdf", 2), 2)
    first, second = FakeStage("a", 900), FakeStage("b", 400)
    out = await ChainOptimizer(stages=[first, second]).run(st, ctx())
    assert out.update["packet"].size_bytes == 400
    assert [a["use"] for a in out.notes["attempts"]] == ["a", "b"]
    assert [a["size_bytes"] for a in out.notes["attempts"]] == [900, 400]
    assert out.notes["winner"] == "b"


async def test_chain_stops_early_when_target_is_met_and_skips_failures(tmp_path: Path) -> None:
    st = state_for(make_pdf(tmp_path / "in.pdf", 2), 2)
    broken, fast, slow = FakeStage("a", None), FakeStage("b", 100), FakeStage("c", 50)
    out = await ChainOptimizer(stages=[broken, fast, slow], target_mb=1.0).run(st, ctx())
    assert out.update["packet"].size_bytes == 100 and slow.calls == 0


async def test_chain_keeps_the_original_when_everything_fails(tmp_path: Path) -> None:
    st = state_for(make_pdf(tmp_path / "in.pdf", 2), 2)
    out = await ChainOptimizer(stages=[FakeStage("a", None)]).run(st, ctx())
    assert out.update == {} and out.notes["status"] == "none"


async def test_pipeline_deletes_optimizer_temp_files_after_the_run(tmp_path: Path) -> None:
    src = make_pdf(tmp_path / "in.pdf", 5)
    seen: list[Path] = []

    class Probe:
        name, version = "probe", "1"
        needs: frozenset[str] = frozenset({"packet"})
        provides: frozenset[str] = frozenset()

        async def run(self, state: State, ctx: Context) -> StageResult:
            seen.append(Path(state.packet.uri))
            assert seen[-1].exists()  # the next stage can read the optimized file
            return StageResult()

    reg = default_registry()
    reg.register("validator", "probe", Probe)
    spec = PipelineSpec.from_dict(
        {
            "stages": [
                {"optimize": {"use": "chain", "stages": [{"use": "qpdf"}, {"use": "pdfcpu"}]}},
                {"validate": {"use": "probe"}},
            ]
        }
    )
    run = await Pipeline.build(spec, reg).run(state_for(src, 5).packet, Checklist(items=[]))
    assert run.status == "ok"
    if shutil.which("qpdf"):
        assert seen[0] != src and not seen[0].exists()  # optimized, then cleaned at run end
    assert src.exists()
