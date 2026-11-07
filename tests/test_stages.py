from __future__ import annotations

from pathlib import Path

import pytest

from docsplit.core.context import Context, InMemoryTracer, Limits
from docsplit.core.llm import LLMRequest, LLMResponse
from docsplit.core.types import (
    Checklist,
    ChecklistItem,
    DocSpan,
    Packet,
    SplitResult,
    State,
)
from docsplit.stages._common import DetectionError, ask_split, merge_boundaries
from docsplit.stages.optimize import CommandOptimizer
from docsplit.stages.validate import CoverageValidator, ValidationFailed


def ctx() -> Context:
    return Context(run_id="t", tracer=InMemoryTracer(), limits=Limits())


def state(result: SplitResult | None = None, pages: int = 6, uri: str = "mem://x") -> State:
    checklist = Checklist(
        items=[
            ChecklistItem(id="A", name="A", max_pages=2),
            ChecklistItem(id="B", name="B", required=True),
        ]
    )
    return State(
        packet=Packet(id="p", uri=uri, page_count=pages, size_bytes=1000),
        checklist=checklist,
        result=result,
    )


def test_merge_boundaries_needs_same_item_and_contiguity() -> None:
    docs = [
        DocSpan(item_id="A", page_start=1, page_end=3),
        DocSpan(item_id="A", page_start=4, page_end=5),  # contiguous: fused
        DocSpan(item_id="A", page_start=7, page_end=8),  # gap: stays separate
        DocSpan(item_id="B", page_start=6, page_end=6),
    ]
    merged = merge_boundaries(docs)
    assert [(d.item_id, d.page_start, d.page_end) for d in merged] == [
        ("A", 1, 5),
        ("B", 6, 6),
        ("A", 7, 8),
    ]


async def test_validator_reports_every_violation_kind() -> None:
    bad = SplitResult(
        documents=[
            DocSpan(item_id="A", page_start=1, page_end=4),  # exceeds max_pages
            DocSpan(item_id="Z", page_start=4, page_end=5),  # unknown id + overlaps page 4
        ]
    )
    out = await CoverageValidator().run(state(bad), ctx())
    violations = " | ".join(out.update["result"].violations)
    for expected in (
        "max_pages",
        "unknown item id",
        "claimed by",
        "not accounted",
        "required item",
    ):
        assert expected in violations


async def test_validator_can_fail_hard() -> None:
    with pytest.raises(ValidationFailed):
        await CoverageValidator(fail_on_violation=True).run(state(SplitResult()), ctx())


class FlakyLLM:
    """Invalid output once, then valid: exercises retry-with-error."""

    def __init__(self, *, always_bad: bool = False) -> None:
        self.calls: list[str] = []
        self.always_bad = always_bad

    async def complete(self, request: LLMRequest) -> LLMResponse:
        self.calls.append(request.user)
        bad = self.always_bad or len(self.calls) == 1
        data = {"documents": [{"item_id": "A", "page_start": 5, "page_end": 1}]} if bad else {}
        return LLMResponse(data=data, tokens_in=10, tokens_out=5, model="flaky")


async def test_ask_split_retries_with_the_validation_error() -> None:
    llm = FlakyLLM()
    result, metrics = await ask_split(llm=llm, request=LLMRequest(system="s", user="u"), ctx=ctx(), attempts=2)
    assert result.documents == [] and metrics.retries == 1 and metrics.llm_calls == 2
    assert "previous answer was invalid" in llm.calls[1]
    assert metrics.tokens_in == 20


async def test_ask_split_gives_up_after_attempts() -> None:
    with pytest.raises(DetectionError):
        await ask_split(
            llm=FlakyLLM(always_bad=True),
            request=LLMRequest(system="s", user="u"),
            ctx=ctx(),
            attempts=2,
        )


@pytest.mark.parametrize(
    ("status", "out_size", "pages", "expected"),
    [
        ("ok", 40, (3, 3), "ok"),
        ("ok", 200, (3, 3), "grew"),
        ("ok", 40, (3, 2), "page_mismatch"),
        ("timeout", 40, (3, 3), "timeout"),
        ("missing", 40, (3, 3), "missing"),
    ],
)
async def test_command_optimizer_never_trusts_the_tool(
    tmp_path: Path, status: str, out_size: int, pages: tuple[int, int], expected: str
) -> None:
    src = tmp_path / "in.pdf"
    src.write_bytes(b"x" * 100)

    async def runner(argv: list[str], limit: float) -> str:
        if status == "ok":
            Path(argv[-1]).write_bytes(b"y" * out_size)
        return status

    counts = {str(src): pages[0]}
    opt = CommandOptimizer(
        command=["tool", "{input}", "{output}"],
        runner=runner,
        page_counter=lambda p: counts.get(str(p), pages[1]),
    )
    st = state(uri=str(src))
    context = ctx()
    out = await opt.run(st, context)
    assert out.notes["status"] == expected
    if expected == "ok":
        assert out.update["packet"].size_bytes == 40
        optimized = Path(out.update["packet"].uri)
        assert optimized.exists() and optimized.parent != tmp_path  # private temp dir
        context.run_cleanups()
        assert not optimized.exists() and not optimized.parent.exists()
    else:
        assert "packet" not in out.update
        assert list(tmp_path.iterdir()) == [src]  # losers are cleaned up
