"""Helpers shared by stages: asking an LLM for a split and merging span lists."""

from __future__ import annotations

from pydantic import ValidationError

from docsplit.core.context import Context
from docsplit.core.llm import LLM, LLMRequest
from docsplit.core.metrics import Metrics
from docsplit.core.types import DocSpan, SplitResult


class DetectionError(RuntimeError):
    """The model never produced a valid split within the allowed attempts."""


async def ask_split(*, llm: LLM, request: LLMRequest, ctx: Context, attempts: int) -> tuple[SplitResult, Metrics]:
    """Call the LLM under the shared ``llm`` limit; on invalid output, retry with the error."""
    metrics = Metrics()
    current = request
    last_error = ""
    for attempt in range(attempts):
        async with ctx.limits("llm"), ctx.tracer.span("llm.complete", attempt=attempt) as span:
            response = await llm.complete(current)
            span.attrs.update(
                model=response.model,
                tokens_in=response.tokens_in,
                tokens_out=response.tokens_out,
                tokens_thinking=response.tokens_thinking,
                cost_usd=response.cost_usd,
            )
        metrics += Metrics(
            tokens_in=response.tokens_in,
            tokens_out=response.tokens_out,
            tokens_thinking=response.tokens_thinking,
            cost_usd=response.cost_usd,
            llm_calls=1,
            models=[response.model],
        )
        try:
            return SplitResult.model_validate(response.data), metrics
        except ValidationError as exc:
            last_error = str(exc)
            metrics.retries += 1
            current = request.model_copy(
                update={"user": f"{request.user}\n\nYour previous answer was invalid:\n{last_error}"}
            )
    raise DetectionError(f"invalid model output after {attempts} attempts: {last_error}")


def merge_boundaries(docs: list[DocSpan]) -> list[DocSpan]:
    """Fuse same-item spans that are exactly contiguous (a document cut by a chunk edge)."""
    merged: list[DocSpan] = []
    for doc in sorted(docs, key=lambda d: (d.page_start, d.page_end)):
        prev = merged[-1] if merged else None
        if prev and prev.item_id == doc.item_id and doc.page_start == prev.page_end + 1:
            merged[-1] = DocSpan(item_id=prev.item_id, page_start=prev.page_start, page_end=doc.page_end)
        else:
            merged.append(doc)
    return merged
