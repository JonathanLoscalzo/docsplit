from __future__ import annotations

import pytest

from docsplit.harness.dataset import GoldenCase
from docsplit.harness.evaluate import compare, evaluate, paired_p_value, render_markdown
from docsplit.pipeline.pipeline import Pipeline


async def test_strategies_trade_quality_for_cost(pipelines: dict[str, Pipeline], cases: list[GoldenCase]) -> None:
    vision = await evaluate(pipelines["multimodal"], cases)
    text = await evaluate(pipelines["ocr_llm"], cases)
    fallback = await evaluate(pipelines["ocr_fallback_llm"], cases)

    assert vision.summary()["exact"] == 1.0
    assert text.summary()["exact"] < 1.0  # blind on the weak scan pages
    assert fallback.summary()["exact"] == 1.0  # OCR on weak pages recovers it
    assert text.summary()["cost_usd"] < vision.summary()["cost_usd"]  # but text is cheaper

    diff = compare(text, fallback)
    assert diff["paired_cases"] == 3 and diff["mean_diff"] > 0
    assert "ocr_fallback_llm" in render_markdown([text, fallback])


async def test_failed_runs_are_excluded_from_averages_not_zero_filled(
    pipelines: dict[str, Pipeline], cases: list[GoldenCase]
) -> None:
    broken = cases[0].model_copy(deep=True)
    broken.id = "broken"
    broken.packet.meta = {}  # inline extractor finds no pages -> the LLM sees nothing
    report = await evaluate(pipelines["multimodal"], [*cases, broken])
    summary = report.summary()
    assert summary["cases"] == 4
    scored_ids = {c.case_id for c in report.scored}
    assert summary["failed"] == 4 - len(scored_ids)


def test_paired_permutation_test_behaves() -> None:
    assert paired_p_value([0.0, 0.0]) == 1.0
    assert paired_p_value([1.0] * 10) < 0.01
    assert paired_p_value([1.0, -1.0, 1.0, -1.0]) == 1.0
    assert paired_p_value([0.5] * 20, seed=1) < 0.05  # sampled branch (n > 16)


@pytest.mark.parametrize("metric", ["precision", "recall", "iou", "exact"])
async def test_compare_supports_every_metric(
    pipelines: dict[str, Pipeline], cases: list[GoldenCase], metric: str
) -> None:
    a = await evaluate(pipelines["multimodal"], cases)
    out = compare(a, a, metric=metric)
    assert out["mean_diff"] == 0 and out["p_value"] == 1.0
