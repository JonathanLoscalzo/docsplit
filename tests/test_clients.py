from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest
from fastmcp import Client

from docsplit.clients.api import create_app
from docsplit.clients.cli import main
from docsplit.clients.mcp import create_mcp
from docsplit.core.registry import Registry
from docsplit.harness.dataset import GoldenCase
from docsplit.pipeline.loader import load_pipelines
from docsplit.service import SplitService

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


@pytest.fixture
def service(registry: Registry) -> SplitService:
    return SplitService(load_pipelines(EXAMPLES / "pipelines", registry), default="multimodal")


def payload(case: GoldenCase, pipeline: str | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {
        "packet": case.packet.model_dump(),
        "checklist": case.checklist.model_dump(),
    }
    if pipeline:
        body["pipeline"] = pipeline
    return body


async def test_http_client(service: SplitService, cases: list[GoldenCase]) -> None:
    transport = httpx.ASGITransport(app=create_app(service))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        assert (await http.get("/healthz")).json() == {"status": "ok"}
        listed = (await http.get("/v1/pipelines")).json()
        assert {p["name"] for p in listed} == {
            "multimodal",
            "ocr_llm",
            "ocr_fallback_llm",
        }

        ok = await http.post("/v1/split", json=payload(cases[0], "ocr_llm"))
        assert ok.status_code == 200 and ok.json()["status"] == "ok"
        assert ok.json()["result"]["documents"]

        missing = await http.post("/v1/split", json=payload(cases[0], "nope"))
        assert missing.status_code == 404


async def test_mcp_client(service: SplitService, cases: list[GoldenCase]) -> None:
    async with Client(create_mcp(service)) as client:
        tools = {t.name for t in await client.list_tools()}
        assert tools == {"list_pipelines", "split_packet"}
        out = await client.call_tool(
            "split_packet",
            {
                "packet": cases[0].packet.model_dump(),
                "checklist": cases[0].checklist.model_dump(),
                "pipeline": "multimodal",
            },
        )
        assert out.data["status"] == "ok"
        assert out.data["result"]["documents"]


def test_cli_eval_and_compare(capsys: pytest.CaptureFixture[str]) -> None:
    data = str(EXAMPLES / "dataset.json")
    pipes = [str(EXAMPLES / "pipelines" / f"{n}.yaml") for n in ("ocr_llm", "ocr_fallback_llm")]
    assert main(["eval", *pipes, "--dataset", data]) == 0
    assert main(["compare", *pipes, "--dataset", data]) == 0
    out = capsys.readouterr().out
    assert "ocr_fallback_llm" in out and "p_value" in out
