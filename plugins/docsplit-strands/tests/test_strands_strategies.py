from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, ClassVar

import pytest
from fake_model import ScriptedModel, multimodal_answer, text_answer

from docsplit.core.registry import Registry
from docsplit.core.types import Checklist, ChecklistItem, Packet, PageText
from docsplit.pipeline.pipeline import Pipeline
from docsplit.pipeline.spec import PipelineSpec
from docsplit_strands.models import build_model
from docsplit_strands.multimodal import StrandsMultimodalDetector

DATASET = Path(__file__).resolve().parents[3] / "examples" / "dataset.json"
CHECKLIST = Checklist(
    items=[
        ChecklistItem(id="FORM_A", name="Identification form"),
        ChecklistItem(id="FORM_B", name="Compliance statement"),
    ]
)
OPTIMIZE = {"optimize": {"use": "chain", "stages": [{"use": "pdfcpu"}, {"use": "qpdf"}]}}


def packet_for(path: Path, pages: int) -> Packet:
    return Packet(id="p", uri=str(path), page_count=pages, size_bytes=path.stat().st_size)


def test_strategies_are_registered_through_entry_points(registry: Registry) -> None:
    assert {"strands_multimodal", "strands_ocr_llm"} <= set(registry.names("detector"))
    assert "rapidocr" in registry.names("ocr_engine")


async def test_multimodal_strategy_end_to_end(registry: Registry, make_pdf: Any) -> None:
    pdf = make_pdf(6)
    model = ScriptedModel(multimodal_answer)
    spec = PipelineSpec.from_dict(
        {
            "name": "mm",
            "stages": [
                OPTIMIZE,
                {
                    "detect": {
                        "use": "chunked",
                        "chunk_size": 4,
                        "inner": {
                            "use": "strands_multimodal",
                            "model": model,
                            "image_format": "png",
                        },
                    }
                },
                {"validate": {"use": "coverage"}},
            ],
        }
    )
    run = await Pipeline.build(spec, registry).run(packet_for(pdf, 6), CHECKLIST)

    assert run.status == "ok", run.error
    assert run.result is not None
    assert [(d.item_id, d.page_start, d.page_end) for d in run.result.documents] == [("FORM_A", 1, 6)]
    assert run.result.violations == []
    # two windows (1-4 and 5-6), one fresh agent call each, one image per page
    images = [sum("image" in b for b in c[0]["content"]) for c in model.calls]
    assert sorted(images) == [2, 4]
    detect = next(s for s in run.stages if s.name == "detect")
    assert detect.metrics.llm_calls == 2 and detect.metrics.tokens_in == 22
    assert detect.metrics.models == ["scripted-1"] and detect.metrics.bytes_in > 0
    # the optimizer chain really ran: pdfcpu first, then qpdf
    optimize = next(s for s in run.stages if s.name == "optimize")
    assert [a["use"] for a in optimize.notes["attempts"]][:1] == ["pdfcpu"]
    if shutil.which("qpdf"):
        assert [a["use"] for a in optimize.notes["attempts"]] == ["pdfcpu", "qpdf"]


class TitleOcr:
    """Pretends to OCR: page n -> the title that page really carries."""

    TITLES: ClassVar[dict[int, str]] = {
        1: "COVER",
        2: "FORM_A",
        3: "FORM_A",
        4: "FORM_A",
        5: "FORM_B",
        6: "FORM_B",
    }

    async def read(self, packet: Packet, number: int) -> PageText:
        return PageText(number=number, text=f"TITLE: {self.TITLES[number]}", quality=0.9, source="ocr")


async def test_ocr_llm_strategy_end_to_end(registry: Registry, make_pdf: Any) -> None:
    pdf = make_pdf(6)  # blank pages: the text layer is empty, so every page goes through OCR
    registry.register("ocr_engine", "title_ocr", TitleOcr)
    model = ScriptedModel(text_answer)
    spec = PipelineSpec.from_dict(
        {
            "name": "ocr",
            "stages": [
                OPTIMIZE,
                {
                    "extract": {
                        "use": "ocr_fallback",
                        "base": {"use": "pdfium"},
                        "engine": {"use": "title_ocr"},
                    }
                },
                {
                    "detect": {
                        "use": "chunked",
                        "chunk_size": 4,
                        "inner": {"use": "strands_ocr_llm", "model": model},
                    }
                },
                {"validate": {"use": "coverage"}},
            ],
        }
    )
    run = await Pipeline.build(spec, registry).run(packet_for(pdf, 6), CHECKLIST)

    assert run.status == "ok", run.error
    assert run.result is not None
    assert [(d.item_id, d.page_start, d.page_end) for d in run.result.documents] == [
        ("FORM_A", 2, 4),
        ("FORM_B", 5, 6),
    ]
    assert [(u.page_start, u.page_end) for u in run.result.unmatched] == [(1, 1)]
    assert next(s for s in run.stages if s.name == "extract").notes["ocr_pages"] == [
        1,
        2,
        3,
        4,
        5,
        6,
    ]
    assert all("image" not in b for c in model.calls for b in c[0]["content"])  # text only
    assert next(s for s in run.stages if s.name == "detect").notes["chunks"] == 2


async def test_invalid_structured_output_is_retried_with_feedback(make_pdf: Any) -> None:
    pdf = make_pdf(2)
    answers = [
        {"documents": [{"item_id": "FORM_A", "page_start": 2, "page_end": 1}]},  # end < start
        {"documents": [{"item_id": "FORM_A", "page_start": 1, "page_end": 2}]},
    ]
    model = ScriptedModel(lambda _messages: answers.pop(0))
    detector = StrandsMultimodalDetector(model=model, image_format="png")

    from docsplit.core.context import Context, InMemoryTracer, Limits
    from docsplit.core.types import State

    ctx = Context(run_id="t", tracer=InMemoryTracer(), limits=Limits())
    out = await detector.run(State(packet=packet_for(pdf, 2), checklist=CHECKLIST), ctx)
    assert out.update["result"].documents[0].page_end == 2
    assert len(model.calls) == 2  # Strands retried the invalid tool input or we re-asked


@pytest.mark.parametrize("name", ["strands_multimodal", "strands_ocr_llm"])
def test_shipped_pipelines_shrink_first_and_build(
    name: str, pipelines_dir: Path, registry: Registry, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("AWS_PROFILE", raising=False)  # no real account needed to build
    for key, value in {
        "AWS_ACCESS_KEY_ID": "test",
        "AWS_SECRET_ACCESS_KEY": "test",
        "AWS_REGION": "us-east-1",
        "DOCSPLIT_MULTIMODAL_MODEL_ID": "test-multimodal",
        "DOCSPLIT_TEXT_MODEL_ID": "test-text",
    }.items():
        monkeypatch.setenv(key, value)

    spec = PipelineSpec.from_yaml(pipelines_dir / f"{name}.yaml")
    first = spec.steps[0]
    assert (first.step, first.use) == ("optimize", "chain")
    assert [s["use"] for s in first.params["stages"]] == ["pdfcpu", "qpdf"]
    model_cfg = next(s for s in spec.steps if s.step == "detect").params["inner"]["model"]
    assert model_cfg["model_id"].startswith("test-") and model_cfg["region_name"] == "us-east-1"

    pipeline = Pipeline.build(spec, registry)  # builds a real BedrockModel (no network call)
    assert pipeline.spec.digest()


def test_shipped_pipelines_fail_clearly_without_model_ids(pipelines_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from docsplit.pipeline.spec import SpecError

    monkeypatch.delenv("DOCSPLIT_MULTIMODAL_MODEL_ID", raising=False)
    with pytest.raises(SpecError, match="DOCSPLIT_MULTIMODAL_MODEL_ID"):
        PipelineSpec.from_yaml(pipelines_dir / "strands_multimodal.yaml")


def test_build_model_passthrough_and_errors() -> None:
    sentinel = object()
    assert build_model(sentinel) is sentinel
    with pytest.raises(ValueError, match="unknown provider"):
        build_model({"provider": "nope"})


def test_detector_requires_exactly_one_model_source() -> None:
    with pytest.raises(ValueError, match="exactly one"):
        StrandsMultimodalDetector()


def test_rapidocr_engine_reads_a_rendered_page(tmp_path: Path) -> None:
    pytest.importorskip("rapidocr")
    import asyncio

    from PIL import Image, ImageDraw, ImageFont

    from docsplit_strands.rapidocr_engine import RapidOcrEngine

    image = Image.new("RGB", (800, 200), "white")
    ImageDraw.Draw(image).text((30, 60), "PURCHASE AGREEMENT", fill="black", font=ImageFont.load_default(size=56))
    pdf = tmp_path / "scan.pdf"
    image.save(pdf, format="PDF")
    packet = Packet(id="p", uri=str(pdf), page_count=1, size_bytes=pdf.stat().st_size)
    page = asyncio.run(RapidOcrEngine().read(packet, 1))
    assert "PURCHASE" in page.text.upper() and page.quality > 0.5 and page.source == "ocr"


async def test_the_strands_span_carries_model_tokens_and_stop_reason(registry: Registry) -> None:
    from docsplit.harness.dataset import load_dataset

    case = load_dataset(DATASET)[0]
    spec = PipelineSpec.from_dict(
        {
            "stages": [
                {"extract": {"use": "inline"}},
                {"detect": {"use": "strands_ocr_llm", "model": ScriptedModel(text_answer)}},
            ]
        }
    )
    run = await Pipeline.build(spec, registry).run(case.packet, case.checklist)
    (span,) = [s for s in run.spans if s["name"] == "strands.invoke"]
    assert span["attrs"]["model"] == "scripted-1"
    assert span["attrs"]["tokens_in"] == 11 and span["attrs"]["tokens_out"] == 7
    assert "stop_reason" in span["attrs"]
