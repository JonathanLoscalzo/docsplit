from __future__ import annotations

from pathlib import Path

import pypdfium2
import pytest

from docsplit.core.registry import Registry
from docsplit.pipeline.defaults import default_registry

PIPELINES = Path(__file__).resolve().parent.parent / "pipelines"


@pytest.fixture
def registry() -> Registry:
    return default_registry()


@pytest.fixture
def pipelines_dir() -> Path:
    return PIPELINES


@pytest.fixture
def make_pdf(tmp_path: Path):
    def make(pages: int, name: str = "packet.pdf") -> Path:
        doc = pypdfium2.PdfDocument.new()
        for _ in range(pages):
            doc.new_page(612, 792)
        path = tmp_path / name
        doc.save(str(path))
        doc.close()
        return path

    return make
