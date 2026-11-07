"""A scripted Strands model: the real Agent runs, only the LLM call is replaced."""

from __future__ import annotations

import json
import re
from collections.abc import AsyncGenerator, Callable
from typing import Any

from strands.models import Model

Respond = Callable[[list[dict[str, Any]]], dict[str, Any]]


class ScriptedModel(Model):
    def __init__(self, respond: Respond, *, model_id: str = "scripted-1") -> None:
        self.respond = respond
        self.model_id = model_id
        self.calls: list[list[dict[str, Any]]] = []

    def update_config(self, **model_config: Any) -> None:
        pass

    def get_config(self) -> dict[str, Any]:
        return {"model_id": self.model_id}

    async def structured_output(  # type: ignore[override]
        self, output_model: Any, prompt: Any, system_prompt: Any = None, **kwargs: Any
    ) -> AsyncGenerator[dict[str, Any], None]:
        yield {"output": output_model.model_validate(self.respond(prompt))}

    async def stream(  # type: ignore[override]
        self, messages: Any, tool_specs: Any = None, system_prompt: Any = None, **kwargs: Any
    ) -> AsyncGenerator[Any, None]:
        self.calls.append(messages)
        payload = self.respond(messages)
        yield {"messageStart": {"role": "assistant"}}
        yield {"contentBlockStart": {"start": {"toolUse": {"toolUseId": "t1", "name": tool_specs[0]["name"]}}}}
        yield {"contentBlockDelta": {"delta": {"toolUse": {"input": json.dumps(payload)}}}}
        yield {"contentBlockStop": {}}
        yield {"messageStop": {"stopReason": "tool_use"}}
        yield {
            "metadata": {
                "usage": {"inputTokens": 11, "outputTokens": 7, "totalTokens": 18},
                "metrics": {"latencyMs": 1},
            }
        }


def blocks(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return messages[0]["content"]


def multimodal_answer(messages: list[dict[str, Any]]) -> dict[str, Any]:
    """One document covering every page that was sent as an image."""
    content = blocks(messages)
    pages = [int(m.group(1)) for b in content if "text" in b and (m := re.fullmatch(r"Page (\d+):", b["text"]))]
    assert sum("image" in b for b in content) == len(pages)  # one image per labelled page
    return {
        "documents": [{"item_id": "FORM_A", "page_start": min(pages), "page_end": max(pages)}],
        "unmatched": [],
    }


_PAGE = re.compile(r"\[page (\d+)\] \(source (\w+), quality ([0-9.]+)\)\n(.*?)(?=\n\[page \d+\]|\Z)", re.S)


def text_answer(messages: list[dict[str, Any]]) -> dict[str, Any]:
    """Group contiguous pages by their `TITLE: X` line; anything else is unmatched."""
    text = "".join(b["text"] for b in blocks(messages) if "text" in b)
    valid = set(re.findall(r"^- (\w+):", text, re.M))
    runs: list[tuple[str, int, int]] = []
    for number, _source, _quality, body in _PAGE.findall(text):
        title = re.search(r"TITLE: (\w+)", body)
        label = title.group(1) if title and title.group(1) in valid else "?"
        if runs and runs[-1][0] == label:
            runs[-1] = (label, runs[-1][1], int(number))
        else:
            runs.append((label, int(number), int(number)))
    return {
        "documents": [{"item_id": lab, "page_start": s, "page_end": e} for lab, s, e in runs if lab != "?"],
        "unmatched": [{"page_start": s, "page_end": e, "reason": "no title"} for lab, s, e in runs if lab == "?"],
    }
