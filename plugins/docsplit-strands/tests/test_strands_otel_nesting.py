"""Strands emits its own OpenTelemetry spans. They must nest under ours, and by default leave no content behind.

Runs in a subprocess: the OpenTelemetry provider is global and can be installed only once per process.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
TESTS = Path(__file__).resolve().parent

SCRIPT = textwrap.dedent(
    """
    import asyncio, json, sys
    from pathlib import Path
    sys.path.insert(0, {tests!r})
    from opentelemetry import trace
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    from docsplit.pipeline.tracing import setup_otel_provider
    from docsplit.otel import OpenTelemetryTracer
    from docsplit.harness.dataset import load_dataset
    from docsplit.pipeline.defaults import default_registry
    from docsplit.pipeline.pipeline import Pipeline
    from docsplit.pipeline.spec import PipelineSpec
    from fake_model import ScriptedModel, text_answer

    sink = InMemorySpanExporter()
    setup_otel_provider(exporters=[sink], content={content})   # BEFORE the first agent exists

    async def main():
        case = load_dataset(Path("examples/dataset.json"))[0]
        spec = PipelineSpec.from_dict({{"stages": [
            {{"extract": {{"use": "inline"}}}},
            {{"detect": {{"use": "strands_ocr_llm", "model": ScriptedModel(text_answer)}}}},
        ]}})
        pipeline = Pipeline.build(spec, default_registry(), tracer_factory=OpenTelemetryTracer)
        run = await pipeline.run(case.packet, case.checklist)
        assert run.status == "ok", run.error
    asyncio.run(main())
    trace.get_tracer_provider().force_flush()
    spans = sink.get_finished_spans()
    by_id = {{s.context.span_id: s for s in spans}}

    # text that is in the prompt, the pages or the answer: it must not appear anywhere when content is off
    SENTINELS = ["TITLE:", "body of page", "multi-document packet", "Checklist:", "FORM_A"]
    def holders(span):
        values = [str(v) for v in (span.attributes or {{}}).values()]
        values += [str(span.status.description or "")]
        values += [str(v) for e in span.events for v in (e.attributes or {{}}).values()]
        return values
    leaks = sorted({{s.name for s in spans if any(t in v for v in holders(s) for t in SENTINELS)}})

    out = [{{
        "name": s.name,
        "parent": by_id[s.parent.span_id].name if s.parent and s.parent.span_id in by_id else None,
        "attrs": sorted(s.attributes or {{}}),
        "events": len(s.events),
    }} for s in spans]
    print("RESULT=" + json.dumps({{"spans": out, "leaks": leaks}}))
    """
)


def run_script(*, content: bool, env: dict[str, str] | None = None) -> dict:
    code = SCRIPT.format(tests=str(TESTS), content=content)
    done = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        env={**os.environ, **(env or {})},
    )
    assert done.returncode == 0, done.stderr[-2000:]
    line = next(ln for ln in done.stdout.splitlines() if ln.startswith("RESULT="))
    return json.loads(line.removeprefix("RESULT="))


def test_strands_spans_nest_under_the_docsplit_span_and_keep_token_usage() -> None:
    spans = {s["name"]: s for s in run_script(content=False)["spans"]}
    assert spans["strands.invoke"]["parent"] == "detect:strands_ocr_llm"
    assert spans["invoke_agent Strands Agents"]["parent"] == "strands.invoke"  # Strands' own span, nested
    assert "gen_ai.usage.input_tokens" in spans["chat"]["attrs"]  # usage survives the filter


# The three ways Strands can record content: span events (default), attributes (for backends that cannot read
# events), and the mode it picks when the endpoint looks like Langfuse.
MODES = {
    "events": {},
    "attributes": {"OTEL_SEMCONV_STABILITY_OPT_IN": "gen_ai_latest_experimental,gen_ai_span_attributes_only"},
    "langfuse-like endpoint": {"OTEL_EXPORTER_OTLP_ENDPOINT": "http://example.invalid/langfuse/api/public/otel"},
}


@pytest.mark.parametrize("mode", MODES)
def test_no_content_leaves_the_process_by_default(mode: str) -> None:
    result = run_script(content=False, env=MODES[mode])
    assert result["leaks"] == [], f"content found in spans {result['leaks']} (mode: {mode})"
    assert all(s["events"] == 0 for s in result["spans"])


@pytest.mark.parametrize("mode", ["events", "attributes"])
def test_content_is_exported_only_when_explicitly_enabled(mode: str) -> None:
    result = run_script(content=True, env=MODES[mode])
    assert result["leaks"], "the control run found no content, so the leak scan above proves nothing"
