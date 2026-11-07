"""The documented custom-stage example must keep working (docs/extending.md)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from docsplit.core.registry import Registry
from docsplit.harness.dataset import load_dataset
from docsplit.harness.evaluate import evaluate
from docsplit.pipeline.defaults import default_registry
from docsplit.pipeline.pipeline import Pipeline
from docsplit.pipeline.spec import PipelineSpec

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def load_example() -> type:
    spec = importlib.util.spec_from_file_location("title_regex", EXAMPLES / "custom_stage" / "title_regex.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.TitleRegexDetector


@pytest.fixture
def registry_with_example() -> Registry:
    registry = default_registry()
    registry.register("detector", "title_regex", load_example())
    return registry


async def test_title_regex_splits_the_bundled_packet_with_real_ocr(registry_with_example: Registry) -> None:
    pytest.importorskip("rapidocr")
    spec = PipelineSpec.from_yaml(EXAMPLES / "custom_stage" / "title_regex.yaml")
    pipeline = Pipeline.build(spec, registry_with_example)
    case = load_dataset(EXAMPLES / "packet" / "dataset.json")[0]
    report = await evaluate(pipeline, [case])
    summary = report.summary()
    assert summary["failed"] == 0 and summary["exact"] == 1.0 and summary["recall"] == 1.0
    assert summary["tokens_in"] == 0  # no model was called


async def test_title_regex_on_synthetic_text(registry_with_example: Registry) -> None:
    spec = PipelineSpec.from_dict(
        {
            "stages": [
                {"extract": {"use": "inline"}},
                {"detect": {"use": "title_regex", "patterns": {"FORM_A": "TITLE: FORM_A", "NOPE": "x"}}},
            ]
        }
    )
    case = load_dataset(EXAMPLES / "dataset.json")[0]  # clean-8: cover, FORM_A x3, FORM_B x2, ANNEX x2
    run = await Pipeline.build(spec, registry_with_example).run(case.packet, case.checklist)
    assert run.result is not None
    assert [(d.item_id, d.page_start, d.page_end) for d in run.result.documents] == [("FORM_A", 2, 4)]
    assert len(run.result.unmatched) == 5  # cover + the pages no pattern knows
