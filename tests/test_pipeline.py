from __future__ import annotations

import pytest

from docsplit.core.registry import Registry, UnknownComponent
from docsplit.core.stage import StageResult
from docsplit.core.types import Checklist, Packet
from docsplit.harness.dataset import GoldenCase
from docsplit.pipeline.conditions import InvalidCondition, parse
from docsplit.pipeline.pipeline import Pipeline, PipelineConfigError
from docsplit.pipeline.spec import PipelineSpec, SpecError


def test_pipelines_build_from_yaml(pipelines: dict[str, Pipeline]) -> None:
    assert set(pipelines) == {"multimodal", "ocr_llm", "ocr_fallback_llm"}


async def test_run_reports_metadata_for_every_stage(pipelines: dict[str, Pipeline], cases: list[GoldenCase]) -> None:
    case = next(c for c in cases if c.id == "long-14")
    run = await pipelines["ocr_llm"].run(case.packet, case.checklist)
    assert run.status == "ok" and run.result is not None
    names = [s.name for s in run.stages]
    assert names == ["extract", "detect", "validate"]
    detect = run.stages[1]
    assert detect.notes["chunks"] == 3 and detect.metrics.llm_calls == 3
    assert run.total.tokens_in > 0 and run.total.cost_usd > 0
    assert any(s["name"] == "chunk" for s in run.spans)  # per-chunk spans are recorded
    assert run.spec_digest == pipelines["ocr_llm"].spec.digest()


async def test_conditional_stage_is_skipped_and_recorded(
    pipelines: dict[str, Pipeline], cases: list[GoldenCase]
) -> None:
    small = next(c for c in cases if c.id == "clean-8")  # 5 MB: below the 20 MB threshold
    big = next(c for c in cases if c.id == "scan-10")  # 30 MB
    skipped = await pipelines["multimodal"].run(small.packet, small.checklist)
    ran = await pipelines["multimodal"].run(big.packet, big.checklist)
    assert skipped.stages[0].skipped is True
    assert ran.stages[0].skipped is False and ran.stages[0].metrics.bytes_out < big.packet.size_bytes


def test_build_rejects_a_stage_whose_inputs_nobody_provides(registry: Registry) -> None:
    spec = PipelineSpec.from_dict({"stages": [{"detect": {"use": "ocr_llm", "llm": {"use": "fake_text"}}}]})
    with pytest.raises(PipelineConfigError, match="page_texts"):
        Pipeline.build(spec, registry)


def test_conditional_stage_does_not_satisfy_later_needs(registry: Registry) -> None:
    spec = PipelineSpec.from_dict(
        {
            "stages": [
                {"extract": {"use": "inline", "when": "page_count > 3"}},
                {"detect": {"use": "ocr_llm", "llm": {"use": "fake_text"}}},
            ]
        }
    )
    with pytest.raises(PipelineConfigError):
        Pipeline.build(spec, registry)


async def test_a_failing_stage_yields_a_failed_run_not_an_exception(
    registry: Registry,
) -> None:
    class Boom:
        name, version = "boom", "1"
        needs: frozenset[str] = frozenset({"packet"})
        provides: frozenset[str] = frozenset()

        async def run(self, state, ctx) -> StageResult:
            raise RuntimeError("kaput")

    reg = Registry()
    reg.register("optimizer", "boom", Boom)
    pipe = Pipeline.build(PipelineSpec.from_dict({"stages": [{"optimize": {"use": "boom"}}]}), reg)
    run = await pipe.run(Packet(id="p", uri="mem://p", page_count=1), Checklist(items=[]))
    assert run.status == "failed" and "kaput" in (run.error or "")
    assert run.stages[0].status == "failed"


def test_spec_and_condition_errors_are_explicit() -> None:
    with pytest.raises(SpecError):
        PipelineSpec.from_dict({"stages": [{"nope": {"use": "x"}}]})
    with pytest.raises(SpecError):
        PipelineSpec.from_dict({"stages": [{"detect": {}}]})
    with pytest.raises(InvalidCondition):
        parse("__import__('os') > 1")


def test_registry_is_pluggable_and_strict() -> None:
    reg = Registry()
    reg.register("llm", "mine", lambda: object())
    with pytest.raises(ValueError, match="already"):
        reg.register("llm", "mine", lambda: object())
    with pytest.raises(UnknownComponent, match="available"):
        reg.create("llm", "other")
    with pytest.raises(ValueError, match="unknown kind"):
        reg.register("nonsense", "x", lambda: object())
