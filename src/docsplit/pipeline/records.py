"""Result stores. The default writes one JSON file per run."""

from __future__ import annotations

import asyncio
import os
from datetime import datetime
from pathlib import Path

from docsplit.pipeline.run_models import RunRecord

DEFAULT_RESULTS_DIR = "tmp"
RESULTS_DIR_ENV = "DOCSPLIT_RESULTS_DIR"


def default_results_dir() -> Path:
    return Path(os.environ.get(RESULTS_DIR_ENV) or DEFAULT_RESULTS_DIR)


class JsonFileResultStore:
    """``<dir>/result_<run_id>_<UTC stamp>.json`` with ``input``, ``metadata`` and ``output``."""

    def __init__(self, directory: Path | None = None) -> None:
        self.directory = directory or default_results_dir()

    async def save(self, record: RunRecord) -> str:
        return await asyncio.to_thread(self._write, record)

    def _write(self, record: RunRecord) -> str:
        self.directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.fromisoformat(record.metadata.finished_at).strftime("%Y%m%dT%H%M%SZ")
        path = self.directory / f"result_{record.metadata.run_id}_{stamp}.json"
        partial = path.with_name(path.name + ".part")  # never leave half-written results behind
        partial.write_text(record.model_dump_json(indent=2), encoding="utf-8")
        partial.replace(path)
        return str(path)
