from pathlib import Path

from docsplit.core.registry import Registry
from docsplit.pipeline.loader import load_pipelines

DEPLOY = Path(__file__).resolve().parent.parent / "deploy" / "pipelines"


def test_web_default_pipeline_builds(registry: Registry) -> None:
    assert "web_default" in load_pipelines(DEPLOY, registry)  # needs the docsplit-litellm plugin installed
