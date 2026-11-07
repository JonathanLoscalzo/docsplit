"""Thin, lock-protected access to pypdfium2 (optional extra ``pdf``). Shared with plugins.

PDFium is not thread-safe: every call goes through one process-wide lock. These functions are
blocking, so async code must call them via ``asyncio.to_thread``. If the lock ever becomes the
bottleneck (measure first), shard the work across processes instead of cleverer locking.
"""

from __future__ import annotations

import importlib
import io
import threading
from pathlib import Path
from typing import Any

PDFIUM_LOCK = threading.Lock()


def _pdfium() -> Any:
    return importlib.import_module("pypdfium2")


def page_count(path: str | Path) -> int:
    with PDFIUM_LOCK:
        doc = _pdfium().PdfDocument(str(path))
        try:
            return len(doc)
        finally:
            doc.close()


def read_page_texts(path: str | Path) -> list[str]:
    """Text layer of every page, in order (empty string where there is none)."""
    with PDFIUM_LOCK:
        doc = _pdfium().PdfDocument(str(path))
        try:
            texts: list[str] = []
            for index in range(len(doc)):
                page = doc[index]
                textpage = page.get_textpage()
                try:
                    texts.append(textpage.get_text_range())
                finally:
                    textpage.close()
                    page.close()
            return texts
        finally:
            doc.close()


def render_pages(
    path: str | Path,
    numbers: list[int],
    *,
    scale: float = 1.0,
    fmt: str = "png",
    quality: int = 80,
) -> list[bytes]:
    """Render 1-based pages to image bytes (``png`` or ``jpeg``); needs Pillow.

    ``scale=1.0`` is 72 dpi. The lock is held for the whole call, so ask for the pages you need
    (a chunk window), not the whole document.
    """
    if fmt not in {"png", "jpeg"}:
        raise ValueError(f"unsupported image format {fmt!r}")
    with PDFIUM_LOCK:
        doc = _pdfium().PdfDocument(str(path))
        try:
            images: list[bytes] = []
            for number in numbers:
                page = doc[number - 1]
                try:
                    image = page.render(scale=scale).to_pil()
                    buffer = io.BytesIO()
                    if fmt == "jpeg":
                        image.convert("RGB").save(buffer, format="JPEG", quality=quality)
                    else:
                        image.save(buffer, format="PNG")
                    images.append(buffer.getvalue())
                finally:
                    page.close()
            return images
        finally:
            doc.close()
