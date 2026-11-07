"""MCP client (FastMCP): lets an agent split packets. Install with the ``mcp`` extra."""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

from docsplit.core.types import Checklist, Packet
from docsplit.service import SplitRequest, SplitService


def create_mcp(service: SplitService) -> FastMCP:
    mcp = FastMCP("docsplit")

    @mcp.tool
    async def list_pipelines() -> list[dict[str, Any]]:
        """List the available split pipelines and the stages each one runs."""
        return [p.model_dump() for p in service.pipelines()]

    @mcp.tool
    async def split_packet(packet: Packet, checklist: Checklist, pipeline: str | None = None) -> dict[str, Any]:
        """Split a multi-document packet into documents using the chosen pipeline."""
        run = await service.split(SplitRequest(packet=packet, checklist=checklist, pipeline=pipeline))
        return run.model_dump(exclude={"spans"})

    return mcp
