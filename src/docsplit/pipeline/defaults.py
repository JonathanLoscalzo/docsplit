"""The default registry: built-in stages plus anything installed as an entry point."""

from __future__ import annotations

from docsplit import testing
from docsplit.core.registry import Registry
from docsplit.stages.detect import ChunkedDetector, MultimodalDetector, OcrLlmDetector
from docsplit.stages.extract import (
    InlineExtractor,
    OcrFallbackExtractor,
    PdfiumExtractor,
)
from docsplit.stages.optimize import (
    ChainOptimizer,
    CommandOptimizer,
    NoopOptimizer,
    PdfcpuOptimizer,
    QpdfOptimizer,
)
from docsplit.stages.validate import CoverageValidator


def default_registry() -> Registry:
    reg = Registry()
    reg.register("optimizer", "noop", NoopOptimizer)
    reg.register("optimizer", "command", CommandOptimizer)
    reg.register("optimizer", "qpdf", QpdfOptimizer)
    reg.register("optimizer", "pdfcpu", PdfcpuOptimizer)
    reg.register("optimizer", "chain", ChainOptimizer)
    reg.register("optimizer", "fake_shrink", testing.FakeShrinkOptimizer)
    reg.register("extractor", "inline", InlineExtractor)
    reg.register("extractor", "pdfium", PdfiumExtractor)
    reg.register("extractor", "ocr_fallback", OcrFallbackExtractor)
    reg.register("detector", "ocr_llm", OcrLlmDetector)
    reg.register("detector", "multimodal", MultimodalDetector)
    reg.register("detector", "chunked", ChunkedDetector)
    reg.register("validator", "coverage", CoverageValidator)
    reg.register("llm", "fake_text", testing.FakeTextLLM)
    reg.register("llm", "fake_vision", testing.FakeVisionLLM)
    reg.register("ocr_engine", "fake_ocr", testing.FakeOcrEngine)
    reg.load_entry_points()
    return reg
