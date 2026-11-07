"""Golden datasets: packets with a checklist and the expected split."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from docsplit.core.types import Checklist, ChecklistItem, Packet, SplitResult


class GoldenCase(BaseModel):
    id: str
    packet: Packet
    checklist: Checklist
    expected: SplitResult
    ground_truth: Literal["complete", "partial"] = "complete"  # see harness/scoring.py


def load_dataset(path: Path) -> list[GoldenCase]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [GoldenCase.model_validate(c) for c in raw["cases"]]


def load_checklist(path: Path) -> Checklist:
    """Read a checklist file: ``{"items": [...]}`` or a plain list of ``{"id", "name"}``."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        raw = raw.get("items", [])
    items = [ChecklistItem(id=str(i["id"]), name=i["name"]) for i in raw]
    return Checklist(version=path.stem, items=items)
