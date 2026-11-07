"""Real OCR engine for ``ocr_fallback``: RapidOCR (ONNX, CPU). Install the ``ocr`` extra."""

from __future__ import annotations

import asyncio
import importlib
import threading
from typing import Any

from docsplit.core import pdfium
from docsplit.core.types import Packet, PageText


class RapidOcrEngine:
    """Renders a page with pdfium and reads it with RapidOCR (quality = mean confidence)."""

    def __init__(self, *, scale: float = 2.0) -> None:
        self.scale = scale
        self._engine: Any = None
        self._lock = threading.Lock()

    async def read(self, packet: Packet, number: int) -> PageText:
        images = await asyncio.to_thread(pdfium.render_pages, packet.uri, [number], scale=self.scale, fmt="png")
        text, quality = await asyncio.to_thread(self._ocr, images[0])
        return PageText(number=number, text=text, quality=quality, source="ocr")

    def _ocr(self, png: bytes) -> tuple[str, float]:
        with self._lock:  # lazy, once; model loading is the expensive part
            if self._engine is None:
                rapidocr = importlib.import_module("rapidocr")
                self._engine = rapidocr.RapidOCR(params={"Global.use_cls": False})
        found = self._engine(png)
        texts = tuple(getattr(found, "txts", None) or ())
        scores = tuple(getattr(found, "scores", None) or ())
        quality = sum(scores) / len(scores) if scores else 0.0
        return "\n".join(texts), float(quality)
