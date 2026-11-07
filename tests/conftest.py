from __future__ import annotations

from pathlib import Path

import pytest

from docsplit.core.registry import Registry
from docsplit.harness.dataset import GoldenCase, load_dataset
from docsplit.pipeline.defaults import default_registry
from docsplit.pipeline.pipeline import Pipeline

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"


@pytest.fixture(scope="session")
def registry() -> Registry:
    return default_registry()


@pytest.fixture(scope="session")
def cases() -> list[GoldenCase]:
    return load_dataset(EXAMPLES / "dataset.json")


@pytest.fixture
def pipelines(registry: Registry) -> dict[str, Pipeline]:
    return {p.stem: Pipeline.from_yaml(p, registry) for p in sorted((EXAMPLES / "pipelines").glob("*.yaml"))}
