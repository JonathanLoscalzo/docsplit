"""Validation: structural checks on a split result, driven by checklist data."""

from __future__ import annotations

from docsplit.core.context import Context
from docsplit.core.stage import StageResult
from docsplit.core.types import State


class ValidationFailed(RuntimeError):
    pass


class CoverageValidator:
    """Checks ids, ranges, overlaps and coverage; records violations (or fails if asked)."""

    name = "coverage"
    version = "1"
    needs: frozenset[str] = frozenset({"packet", "checklist", "result"})
    provides: frozenset[str] = frozenset({"result"})

    def __init__(self, *, fail_on_violation: bool = False) -> None:
        self.fail_on_violation = fail_on_violation

    async def run(self, state: State, ctx: Context) -> StageResult:
        result = state.result
        if result is None:  # unreachable when built via Pipeline (`needs` is checked)
            raise ValueError("coverage validator needs a result; run a detector first")
        total = state.packet.page_count
        items = {i.id: i for i in state.checklist.items}
        violations: list[str] = []
        covered: dict[int, str] = {}

        spans = [(d.page_start, d.page_end, d.item_id) for d in result.documents]
        spans += [(u.page_start, u.page_end, "unmatched") for u in result.unmatched]
        for start, end, label in spans:
            if end > total:
                violations.append(f"{label}: pages {start}-{end} exceed packet ({total} pages)")
            for page in range(start, min(end, total) + 1):
                if page in covered:
                    violations.append(f"page {page} claimed by {covered[page]} and {label}")
                covered[page] = label

        missing = [p for p in range(1, total + 1) if p not in covered]
        if missing:
            violations.append(f"pages not accounted for: {_ranges(missing)}")

        for doc in result.documents:
            item = items.get(doc.item_id)
            if item is None:
                violations.append(f"unknown item id {doc.item_id!r}")
            elif item.max_pages and doc.page_end - doc.page_start + 1 > item.max_pages:
                violations.append(f"{doc.item_id}: exceeds max_pages={item.max_pages}")
        found = {d.item_id for d in result.documents}
        violations += [f"required item {i.id!r} not found" for i in items.values() if i.required and i.id not in found]

        if violations and self.fail_on_violation:
            raise ValidationFailed("; ".join(violations))
        return StageResult(
            update={"result": result.model_copy(update={"violations": violations})},
            notes={"violations": len(violations)},
        )


def _ranges(pages: list[int]) -> str:
    out: list[str] = []
    start = prev = pages[0]
    for p in pages[1:]:
        if p != prev + 1:
            out.append(f"{start}-{prev}" if start != prev else str(start))
            start = p
        prev = p
    out.append(f"{start}-{prev}" if start != prev else str(start))
    return ",".join(out)
