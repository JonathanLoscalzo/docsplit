"""Domain types. Everything is a pydantic model so it can cross a process boundary later."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, model_validator

_MIB = 1024 * 1024


class Packet(BaseModel):
    """A multi-document PDF. Large payloads travel by reference (``uri``), never by value."""

    id: str
    uri: str
    page_count: int = Field(ge=1)
    size_bytes: int = Field(default=0, ge=0)
    meta: dict[str, Any] = Field(default_factory=dict)

    @property
    def size_mb(self) -> float:
        return self.size_bytes / _MIB


class PageText(BaseModel):
    number: int = Field(ge=1)
    text: str
    quality: float = Field(default=1.0, ge=0.0, le=1.0)
    source: str = "text_layer"


class ChecklistItem(BaseModel):
    id: str
    name: str
    aliases: list[str] = Field(default_factory=list)
    max_pages: int | None = Field(default=None, ge=1)
    required: bool = False


class Checklist(BaseModel):
    """What we expect to find in a packet. Versioned data, not code."""

    version: str = "unversioned"
    items: list[ChecklistItem]

    def ids(self) -> set[str]:
        return {item.id for item in self.items}


class DocSpan(BaseModel):
    item_id: str
    page_start: int = Field(ge=1)
    page_end: int = Field(ge=1)

    @model_validator(mode="after")
    def _ordered(self) -> DocSpan:
        if self.page_end < self.page_start:
            raise ValueError("page_end must be >= page_start")
        return self


class Unmatched(BaseModel):
    page_start: int = Field(ge=1)
    page_end: int = Field(ge=1)
    reason: str


class SplitResult(BaseModel):
    documents: list[DocSpan] = Field(default_factory=list)
    unmatched: list[Unmatched] = Field(default_factory=list)
    violations: list[str] = Field(default_factory=list)


class State(BaseModel):
    """The only thing that flows between stages. Stages read fields and return updates."""

    packet: Packet
    checklist: Checklist
    page_texts: list[PageText] | None = None
    result: SplitResult | None = None
    window: tuple[int, int] | None = None  # 1-based inclusive page window (set by chunking)
