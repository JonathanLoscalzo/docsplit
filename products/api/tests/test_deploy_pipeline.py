from pathlib import Path

import pytest

from docsplit.core.registry import Registry
from docsplit.pipeline.loader import load_pipelines

PIPELINES = Path(__file__).resolve().parent.parent / "pipelines"


def test_web_default_pipeline_builds(registry: Registry) -> None:
    assert "web_default" in load_pipelines(PIPELINES, registry)  # needs the docsplit-litellm plugin installed


def test_web_ocr_pipeline_builds(registry: Registry) -> None:
    pytest.importorskip("rapidocr")  # only in the image built with WITH_OCR=1
    assert "web_ocr" in load_pipelines(PIPELINES.parent / "pipelines-ocr", registry)
