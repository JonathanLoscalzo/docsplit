"""The only place that talks to Strands: run an agent and get a validated split plus metrics."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol

from pydantic import BaseModel, Field, ValidationError
from strands import Agent
from strands.types.exceptions import StructuredOutputException

from docsplit.core.context import Context
from docsplit.core.metrics import Metrics
from docsplit.core.types import DocSpan, SplitResult, Unmatched
from docsplit_strands.models import model_name


class SplitOutput(BaseModel):
    """What the model must return (via Strands' structured output tool)."""

    documents: list[DocSpan] = Field(default_factory=list)
    unmatched: list[Unmatched] = Field(default_factory=list)


class AgentLike(Protocol):
    async def invoke_async(self, prompt: Any, **kwargs: Any) -> Any: ...


AgentFactory = Callable[[str], AgentLike]
"""system_prompt -> a FRESH agent. Strands agents keep history and reject concurrent calls, so
every call (and every chunk running in parallel) gets its own."""


def make_agent_factory(model: Any) -> AgentFactory:
    def factory(system_prompt: str) -> AgentLike:
        return Agent(model=model, system_prompt=system_prompt, callback_handler=None)

    return factory


class DetectionFailed(RuntimeError):
    pass


def _cost(*, tokens_in: int, tokens_out: int, pricing: dict[str, float] | None) -> float:
    if not pricing:
        return 0.0
    return (
        tokens_in * pricing.get("input_per_mtok", 0.0) + tokens_out * pricing.get("output_per_mtok", 0.0)
    ) / 1_000_000


async def run_split(
    *,
    factory: AgentFactory,
    model: Any,
    system_prompt: str,
    content: list[dict[str, Any]],
    ctx: Context,
    attempts: int,
    pricing: dict[str, float] | None,
) -> tuple[SplitResult, Metrics]:
    """Invoke a fresh agent (under the shared ``llm`` limit) and retry on invalid output."""
    metrics = Metrics()
    last_error = ""
    prompt = content
    for attempt in range(attempts):
        agent = factory(system_prompt)
        try:
            async with (
                ctx.limits("llm"),
                ctx.tracer.span("strands.invoke", attempt=attempt, model=model_name(model)) as span,
            ):
                result = await agent.invoke_async(prompt, structured_output_model=SplitOutput)
                usage = result.metrics.accumulated_usage
                span.attrs.update(
                    tokens_in=int(usage.get("inputTokens", 0)),
                    tokens_out=int(usage.get("outputTokens", 0)),
                    stop_reason=str(result.stop_reason),
                )
        except (StructuredOutputException, ValidationError) as exc:
            last_error = str(exc)
            metrics.retries += 1
            prompt = [
                *content,
                {"text": f"Your previous answer was invalid, fix it:\n{last_error}"},
            ]
            continue
        tokens_in, tokens_out = int(usage.get("inputTokens", 0)), int(usage.get("outputTokens", 0))
        metrics += Metrics(
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_usd=_cost(tokens_in=tokens_in, tokens_out=tokens_out, pricing=pricing),
            llm_calls=1,
            models=[model_name(model)],
        )
        output: SplitOutput = SplitOutput.model_validate(result.structured_output.model_dump())
        return (
            SplitResult(documents=output.documents, unmatched=output.unmatched),
            metrics,
        )
    raise DetectionFailed(f"no valid structured output after {attempts} attempts: {last_error}")
