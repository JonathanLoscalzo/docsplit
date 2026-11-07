"""Strategy 2: Strands + a text-only model that reads the text/OCR of the pages."""

from __future__ import annotations

from typing import Any

from docsplit.core.context import Context
from docsplit.core.stage import StageResult
from docsplit.core.types import Checklist, PageText, State
from docsplit_strands.agent import AgentFactory, make_agent_factory, run_split
from docsplit_strands.models import build_model
from docsplit_strands.prompts import get_system_prompt


def _checklist_text(checklist: Checklist) -> str:
    return "Checklist:\n" + "\n".join(f"- {i.id}: {i.name}" for i in checklist.items)


class StrandsOcrLlmDetector:
    """Sends the page texts (text layer, or OCR where it was weak) to a text model.

    Needs ``page_texts`` from an earlier ``extract`` stage; it never touches the PDF itself.
    """

    name = "strands_ocr_llm"
    version = "1"
    needs: frozenset[str] = frozenset({"packet", "checklist", "page_texts"})
    provides: frozenset[str] = frozenset({"result"})

    def __init__(
        self,
        *,
        model: Any = None,
        agent_factory: AgentFactory | None = None,
        prompt: str = "v1",
        attempts: int = 2,
        max_chars_per_page: int = 1500,
        pricing: dict[str, float] | None = None,
    ) -> None:
        if (model is None) == (agent_factory is None):
            raise ValueError("pass exactly one of `model` or `agent_factory`")
        self.model = build_model(model) if model is not None else None
        self.factory = agent_factory or make_agent_factory(self.model)
        self.system_prompt = get_system_prompt("text", prompt)
        self.attempts = attempts
        self.max_chars = max_chars_per_page
        self.pricing = pricing

    async def run(self, state: State, ctx: Context) -> StageResult:
        start, end = state.window or (1, state.packet.page_count)
        pages = [t for t in (state.page_texts or []) if start <= t.number <= end]
        content: list[dict[str, Any]] = [{"text": f"{_checklist_text(state.checklist)}\n\n{self._pages_block(pages)}"}]
        result, metrics = await run_split(
            factory=self.factory,
            model=self.model,
            system_prompt=self.system_prompt,
            content=content,
            ctx=ctx,
            attempts=self.attempts,
            pricing=self.pricing,
        )
        metrics.pages = len(pages)
        ocr_pages = sum(t.source == "ocr" for t in pages)
        return StageResult(update={"result": result}, metrics=metrics, notes={"ocr_pages": ocr_pages})

    def _pages_block(self, pages: list[PageText]) -> str:
        return "\n".join(
            f"[page {p.number}] (source {p.source}, quality {p.quality:.2f})\n{p.text[: self.max_chars]}" for p in pages
        )
