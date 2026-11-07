"""Tiny, safe condition language for ``when:`` (no eval): ``<fact> <op> <number>``."""

from __future__ import annotations

import operator
import re
from collections.abc import Callable, Mapping

from docsplit.core.types import State

_COND = re.compile(r"^\s*([a-z_]+)\s*(>=|<=|==|!=|>|<)\s*(-?\d+(?:\.\d+)?)\s*$")
_OPS: dict[str, Callable[[float, float], bool]] = {
    ">=": operator.ge,
    "<=": operator.le,
    "==": operator.eq,
    "!=": operator.ne,
    ">": operator.gt,
    "<": operator.lt,
}
FACTS = ("size_mb", "page_count", "min_text_quality")


class InvalidCondition(ValueError):
    pass


def facts(state: State) -> Mapping[str, float | None]:
    qualities = [t.quality for t in state.page_texts or []]
    return {
        "size_mb": state.packet.size_mb,
        "page_count": float(state.packet.page_count),
        "min_text_quality": min(qualities) if qualities else None,
    }


def parse(expr: str) -> Callable[[State], bool]:
    match = _COND.match(expr)
    if not match or match.group(1) not in FACTS:
        raise InvalidCondition(f"bad condition {expr!r}; use '<{'|'.join(FACTS)}> <op> <number>'")
    fact, op, raw = match.groups()
    compare, target = _OPS[op], float(raw)

    def check(state: State) -> bool:
        value = facts(state)[fact]
        return value is not None and compare(value, target)

    return check
