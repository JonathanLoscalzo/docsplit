from __future__ import annotations

import pytest

from docsplit.core.registry import Registry
from docsplit.pipeline.defaults import default_registry


@pytest.fixture(scope="session")
def registry() -> Registry:
    return default_registry()
