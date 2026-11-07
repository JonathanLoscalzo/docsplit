"""Example of a custom strategy with NO model: split by titles found in the page text.

It is a normal detector: it reads ``page_texts`` and the checklist from the state and returns a
``SplitResult``. See docs/extending.md.
"""

from __future__ import annotations

import re

from docsplit.core.context import Context
from docsplit.core.metrics import Metrics
from docsplit.core.stage import StageResult
from docsplit.core.types import DocSpan, SplitResult, State, Unmatched


class TitleRegexDetector:
    """``patterns`` maps a checklist item id to a regex. A page whose text matches starts that item;
    a page that says "(continued)" without matching anything continues the previous one."""

    name = "title_regex"
    version = "1"
    needs: frozenset[str] = frozenset({"packet", "checklist", "page_texts"})
    provides: frozenset[str] = frozenset({"result"})

    def __init__(self, *, patterns: dict[str, str]) -> None:
        self.patterns = {item_id: re.compile(rx, re.IGNORECASE) for item_id, rx in patterns.items()}

    async def run(self, state: State, ctx: Context) -> StageResult:
        known = state.checklist.ids()
        labels: list[tuple[int, str | None]] = []
        previous: str | None = None
        for page in sorted(state.page_texts or [], key=lambda p: p.number):
            label = next((i for i, rx in self.patterns.items() if i in known and rx.search(page.text)), None)
            if label is None and previous and re.search(r"\(continued\)", page.text, re.IGNORECASE):
                label = previous
            labels.append((page.number, label))
            previous = label

        documents: list[DocSpan] = []
        unmatched: list[Unmatched] = []
        for number, label in labels:
            if label is None:
                unmatched.append(Unmatched(page_start=number, page_end=number, reason="no title matched"))
            elif documents and documents[-1].item_id == label and documents[-1].page_end == number - 1:
                documents[-1] = documents[-1].model_copy(update={"page_end": number})
            else:
                documents.append(DocSpan(item_id=label, page_start=number, page_end=number))
        return StageResult(
            update={"result": SplitResult(documents=documents, unmatched=unmatched)},
            metrics=Metrics(pages=len(labels)),
            notes={"matched_pages": sum(label is not None for _, label in labels)},
        )
