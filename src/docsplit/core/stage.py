"""The stage contract."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from docsplit.core.context import Context
from docsplit.core.metrics import Metrics
from docsplit.core.types import State


@dataclass
class StageResult:
    """What a stage returns: state updates, its metrics and free-form notes."""

    update: dict[str, Any] = field(default_factory=dict)
    metrics: Metrics = field(default_factory=Metrics)
    notes: dict[str, Any] = field(default_factory=dict)


class Stage(Protocol):
    """A unit of work. ``needs``/``provides`` are ``State`` field names, checked at build time."""

    name: str
    version: str
    needs: frozenset[str]
    provides: frozenset[str]

    async def run(self, state: State, ctx: Context) -> StageResult: ...
