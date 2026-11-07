from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import httpx
import pytest

from docsplit.clients.api import create_app
from docsplit.clients.cli import main
from docsplit.core.registry import Registry
from docsplit.harness.dataset import GoldenCase
from docsplit.pipeline.loader import load_pipelines
from docsplit.pipeline.pipeline import Pipeline
from docsplit.pipeline.records import JsonFileResultStore
from docsplit.pipeline.run_models import RunRecord
from docsplit.service import SplitService

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NAME = re.compile(r"^result_[0-9a-f]{32}_\d{8}T\d{6}Z\.json$")


async def test_every_run_is_saved_with_input_metadata_and_output(
    registry: Registry, cases: list[GoldenCase], tmp_path: Path
) -> None:
    store = JsonFileResultStore(tmp_path / "out")
    pipe = Pipeline.from_yaml(EXAMPLES / "pipelines" / "ocr_fallback_llm.yaml", registry, result_store=store)
    case = next(c for c in cases if c.id == "scan-10")
    run = await pipe.run(case.packet, case.checklist)

    assert run.record_path is not None
    path = Path(run.record_path)
    assert path.parent == tmp_path / "out" and NAME.match(path.name)
    assert run.run_id in path.name
    assert not list(path.parent.glob("*.part"))  # no half-written leftovers

    data = json.loads(path.read_text(encoding="utf-8"))
    assert set(data) == {"input", "metadata", "output"}
    assert data["input"]["packet"]["id"] == "scan-10"
    assert data["input"]["checklist"]["items"][0]["id"] == "FORM_A"
    meta = data["metadata"]
    assert meta["run_id"] == run.run_id and meta["status"] == "ok"
    assert meta["spec_digest"] == pipe.spec.digest() and meta["spec"]["name"] == "ocr_fallback_llm"
    assert [s["name"] for s in meta["stages"]] == ["optimize", "extract", "detect", "validate"]
    assert meta["total"]["tokens_in"] > 0 and meta["spans"]
    assert meta["started_at"] < meta["finished_at"] and meta["docsplit_version"]
    assert data["output"]["documents"][0]["item_id"] == "FORM_A"
    RunRecord.model_validate(data)  # the file is a valid record


async def test_no_store_means_no_files_and_no_path(
    registry: Registry, cases: list[GoldenCase], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    pipe = Pipeline.from_yaml(EXAMPLES / "pipelines" / "ocr_llm.yaml", registry)
    run = await pipe.run(cases[0].packet, cases[0].checklist)
    assert run.record_path is None and not (tmp_path / "tmp").exists()


class BrokenStore:
    async def save(self, record: RunRecord) -> str:
        raise OSError("disk full")


async def test_a_storage_failure_never_fails_the_run(registry: Registry, cases: list[GoldenCase]) -> None:
    pipe = Pipeline.from_yaml(EXAMPLES / "pipelines" / "ocr_llm.yaml", registry, result_store=BrokenStore())
    run = await pipe.run(cases[0].packet, cases[0].checklist)
    assert run.status == "ok" and run.record_path is None


async def test_failed_runs_are_saved_too(registry: Registry, cases: list[GoldenCase], tmp_path: Path) -> None:
    broken = cases[0].model_copy(deep=True)
    broken.packet.meta = {}  # no pages -> the fake vision model finds nothing -> validation fails
    pipe = Pipeline.from_yaml(
        EXAMPLES / "pipelines" / "multimodal.yaml",
        registry,
        result_store=JsonFileResultStore(tmp_path),
    )
    run = await pipe.run(broken.packet, broken.checklist)
    assert run.record_path is not None
    saved = json.loads(Path(run.record_path).read_text(encoding="utf-8"))
    assert saved["metadata"]["status"] == run.status


async def test_http_response_points_to_the_saved_file(
    registry: Registry, cases: list[GoldenCase], tmp_path: Path
) -> None:
    service = SplitService(
        load_pipelines(EXAMPLES / "pipelines", registry, result_store=JsonFileResultStore(tmp_path)),
        default="ocr_llm",
    )
    body: dict[str, Any] = {
        "packet": cases[0].packet.model_dump(),
        "checklist": cases[0].checklist.model_dump(),
    }
    transport = httpx.ASGITransport(app=create_app(service))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        reply = (await http.post("/v1/split", json=body)).json()
    assert Path(reply["record_path"]).exists() and len(list(tmp_path.iterdir())) == 1


def test_cli_saves_only_when_asked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DOCSPLIT_RESULTS_DIR", raising=False)
    data = str(EXAMPLES / "dataset.json")
    pipe = str(EXAMPLES / "pipelines" / "ocr_llm.yaml")
    out = tmp_path / "records"
    assert main(["eval", pipe, "--dataset", data, "--results-dir", str(out)]) == 0
    assert not out.exists()  # eval does not save unless asked
    assert main(["eval", pipe, "--dataset", data, "--results-dir", str(out), "--save-results"]) == 0
    assert len(list(out.glob("result_*.json"))) == 3  # one per case
