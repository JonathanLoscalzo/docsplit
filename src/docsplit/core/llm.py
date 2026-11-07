"""LLM and OCR ports. Real providers are adapters that implement these protocols."""

from __future__ import annotations

from typing import Any, Protocol

from pydantic import BaseModel, Field

from docsplit.core.types import Packet, PageText


class LLMRequest(BaseModel):
    system: str
    user: str
    pages: list[int] = Field(default_factory=list)  # pages to attach as images (multimodal)
    packet_uri: str | None = None
    context: dict[str, Any] = Field(default_factory=dict)  # opaque; real adapters may ignore it


class LLMResponse(BaseModel):
    data: dict[str, Any]
    tokens_in: int = 0
    tokens_out: int = 0
    tokens_thinking: int = 0
    cost_usd: float = 0.0
    model: str = "unknown"


class LLM(Protocol):
    async def complete(self, request: LLMRequest) -> LLMResponse: ...


class OcrEngine(Protocol):
    async def read(self, packet: Packet, number: int) -> PageText: ...
