"""Strategy 1: Strands + a multimodal model that looks at images of the pages."""

from __future__ import annotations

import asyncio
from typing import Any

from docsplit.core import pdfium
from docsplit.core.context import Context
from docsplit.core.stage import StageResult
from docsplit.core.types import Checklist, State
from docsplit_strands.agent import AgentFactory, make_agent_factory, run_split
from docsplit_strands.models import build_model
from docsplit_strands.prompts import get_system_prompt


def _checklist_text(checklist: Checklist) -> str:
    return "Checklist:\n" + "\n".join(f"- {i.id}: {i.name}" for i in checklist.items)


class StrandsMultimodalDetector:
    """Renders the pages of the window to images and asks a multimodal model to split them.

    Pass ``model`` (a Strands model, or ``{provider: bedrock, model_id: ...}``) or an
    ``agent_factory`` (tests, custom agents). Compose with ``chunked`` for long packets.
    """

    name = "strands_multimodal"
    version = "1"
    needs: frozenset[str] = frozenset({"packet", "checklist"})
    provides: frozenset[str] = frozenset({"result"})

    def __init__(
        self,
        *,
        model: Any = None,
        agent_factory: AgentFactory | None = None,
        prompt: str = "v1",
        attempts: int = 2,
        scale: float = 1.0,
        image_format: str = "jpeg",
        pricing: dict[str, float] | None = None,
    ) -> None:
        if (model is None) == (agent_factory is None):
            raise ValueError("pass exactly one of `model` or `agent_factory`")
        self.model = build_model(model) if model is not None else None
        self.factory = agent_factory or make_agent_factory(self.model)
        self.system_prompt = get_system_prompt("multimodal", prompt)
        self.attempts = attempts
        self.scale = scale
        self.image_format = image_format
        self.pricing = pricing

    async def run(self, state: State, ctx: Context) -> StageResult:
        start, end = state.window or (1, state.packet.page_count)
        numbers = list(range(start, end + 1))
        async with ctx.limits("cpu"), ctx.tracer.span("render", pages=len(numbers)):
            images = await asyncio.to_thread(
                pdfium.render_pages,
                state.packet.uri,
                numbers,
                scale=self.scale,
                fmt=self.image_format,
            )
        content: list[dict[str, Any]] = [{"text": f"{_checklist_text(state.checklist)}\n\nPages {start}-{end} follow."}]
        for number, image in zip(numbers, images, strict=True):
            content.append({"text": f"Page {number}:"})
            content.append({"image": {"format": self.image_format, "source": {"bytes": image}}})

        result, metrics = await run_split(
            factory=self.factory,
            model=self.model,
            system_prompt=self.system_prompt,
            content=content,
            ctx=ctx,
            attempts=self.attempts,
            pricing=self.pricing,
        )
        metrics.pages = len(numbers)
        metrics.bytes_in = sum(len(i) for i in images)  # image bytes sent to the model
        return StageResult(update={"result": result}, metrics=metrics, notes={"images": len(images)})
