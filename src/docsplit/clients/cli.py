"""Command line client: evaluate, compare, serve over HTTP or MCP."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from docsplit.harness.dataset import load_checklist, load_dataset
from docsplit.harness.evaluate import compare, evaluate, render_markdown
from docsplit.pipeline.defaults import default_registry
from docsplit.pipeline.loader import load_pipelines
from docsplit.pipeline.pipeline import Pipeline
from docsplit.pipeline.records import JsonFileResultStore
from docsplit.pipeline.run_models import ResultStore, StageReport
from docsplit.pipeline.tracing import TRACING_ENV, TracingConfigError, parse_tokens, tracer_factory_from_env
from docsplit.service import SplitService


def _save_args(parser: argparse.ArgumentParser, *, default_on: bool) -> None:
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=None,
        help="where run records go (default: $DOCSPLIT_RESULTS_DIR or ./tmp)",
    )
    if default_on:
        parser.add_argument("--no-save", action="store_true", help="do not save run records")
    else:
        parser.add_argument("--save-results", action="store_true", help="save a record per run")


def _store(args: argparse.Namespace) -> ResultStore | None:
    enabled = not args.no_save if hasattr(args, "no_save") else args.save_results
    return JsonFileResultStore(args.results_dir) if enabled else None


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="docsplit")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("split", help="split one real PDF with one pipeline")
    sp.add_argument("pdf", type=Path, help="the multi-document PDF")
    sp.add_argument("--checklist", type=Path, required=True, help="JSON: list of {id, name}")
    sp.add_argument("--pipeline", type=Path, required=True, help="pipeline YAML")
    sp.add_argument("--json", action="store_true", help="print the full result as JSON")
    _save_args(sp, default_on=True)

    ev = sub.add_parser("eval", help="evaluate pipelines over a golden dataset")
    ev.add_argument("pipelines", nargs="+", type=Path, help="pipeline YAML files")
    ev.add_argument("--dataset", type=Path, required=True)
    _save_args(ev, default_on=False)

    cmp_ = sub.add_parser("compare", help="paired comparison of two pipelines")
    cmp_.add_argument("a", type=Path)
    cmp_.add_argument("b", type=Path)
    cmp_.add_argument("--dataset", type=Path, required=True)
    cmp_.add_argument("--metric", default="exact", choices=["precision", "recall", "iou", "exact"])
    _save_args(cmp_, default_on=False)

    for name, help_ in (
        ("serve", "HTTP API (needs the `api` extra)"),
        ("mcp", "MCP server (`mcp` extra)"),
    ):
        s = sub.add_parser(name, help=help_)
        s.add_argument("--pipelines", type=Path, default=Path("examples/pipelines"))
        _save_args(s, default_on=True)
        if name == "serve":
            s.add_argument("--host", default="127.0.0.1")
            s.add_argument("--port", type=int, default=8000)
    return p


def _mb(size: int) -> str:
    return f"{size / 1048576:.2f} MB"


def _describe_stage(report: StageReport) -> str:
    """One readable line per stage, built from the metrics and notes it reported."""
    metrics, notes = report.metrics, report.notes
    if report.skipped:
        return f"skipped (when {notes.get('when')})"
    if report.status != "ok":
        return f"FAILED {notes.get('error')}"
    if report.name == "optimize":
        if metrics.bytes_out:
            saved = (1 - metrics.bytes_out / metrics.bytes_in) * 100 if metrics.bytes_in else 0.0
            tool = notes.get("winner") or report.use
            return f"{tool}: {_mb(metrics.bytes_in)} -> {_mb(metrics.bytes_out)} (-{saved:.1f}%)"
        tried = ", ".join(f"{a['use']}={a['status']}" for a in notes.get("attempts", []))
        return f"kept the original file ({tried or notes.get('status')})"
    if report.name == "extract":
        return f"{metrics.pages} pages read, {len(notes.get('ocr_pages', []))} through OCR"
    if report.name == "detect":
        return f"{metrics.llm_calls} model calls, {metrics.tokens_in} tokens in / {metrics.tokens_out} out"
    if report.name == "validate":
        return f"{notes.get('violations', 0)} violations"
    return "ok"


async def _split(args: argparse.Namespace) -> int:
    from docsplit.core import pdfium
    from docsplit.core.types import Packet

    for label, path in (("PDF", args.pdf), ("checklist", args.checklist), ("pipeline", args.pipeline)):
        if not path.is_file():
            print(f"error: {label} file not found: {path}  (working directory: {Path.cwd()})", file=sys.stderr)
            return 2
    pdf = args.pdf.resolve()
    packet = Packet(
        id=pdf.stem,
        uri=str(pdf),
        page_count=await asyncio.to_thread(pdfium.page_count, pdf),
        size_bytes=pdf.stat().st_size,
    )
    pipeline = Pipeline.from_yaml(
        args.pipeline, default_registry(), result_store=_store(args), tracer_factory=tracer_factory_from_env()
    )
    run = await pipeline.run(packet, load_checklist(args.checklist))
    if args.json:
        print(run.model_dump_json(indent=2))
        return 0 if run.status == "ok" else 1
    print(f"{run.pipeline}: {run.status}" + (f" ({run.error})" if run.error else ""))
    names = {i.id: i.name for i in load_checklist(args.checklist).items}
    for doc in run.result.documents if run.result else []:
        print(f"  pages {doc.page_start:>3}-{doc.page_end:<3} {doc.item_id}  {names.get(doc.item_id, '?')}")
    for gap in run.result.unmatched if run.result else []:
        print(f"  pages {gap.page_start:>3}-{gap.page_end:<3} (unmatched) {gap.reason[:70]}")
    print("stages:")
    for report in run.stages:
        print(f"  {report.name:<9} {_describe_stage(report)}  [{report.metrics.duration_s:.1f}s]")
    total = run.total
    print(f"total: {total.duration_s:.1f}s" + (f"\nrecord: {run.record_path}" if run.record_path else ""))
    return 0 if run.status == "ok" else 1


async def _eval(args: argparse.Namespace) -> int:
    registry = default_registry()
    cases = load_dataset(args.dataset)
    store = _store(args)
    tracers = tracer_factory_from_env()
    reports = [
        await evaluate(Pipeline.from_yaml(p, registry, result_store=store, tracer_factory=tracers), cases)
        for p in args.pipelines
    ]
    print(render_markdown(reports))
    return 0


async def _compare(args: argparse.Namespace) -> int:
    registry = default_registry()
    cases = load_dataset(args.dataset)
    store = _store(args)
    tracers = tracer_factory_from_env()
    a = await evaluate(Pipeline.from_yaml(args.a, registry, result_store=store, tracer_factory=tracers), cases)
    b = await evaluate(Pipeline.from_yaml(args.b, registry, result_store=store, tracer_factory=tracers), cases)
    print(render_markdown([a, b]))
    print()
    for key, value in compare(a, b, metric=args.metric).items():
        print(f"{key}: {value:.4f}" if isinstance(value, float) else f"{key}: {value}")
    return 0


def main(argv: list[str] | None = None) -> int:
    load_dotenv()  # .env in the working directory (gitignored); real env vars win
    args = _parser().parse_args(argv)
    try:
        parse_tokens(os.environ.get(TRACING_ENV, ""))  # fail early, with a clear message
    except TracingConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.cmd == "split":
        return asyncio.run(_split(args))
    if args.cmd == "eval":
        return asyncio.run(_eval(args))
    if args.cmd == "compare":
        return asyncio.run(_compare(args))

    pipelines = load_pipelines(
        args.pipelines, default_registry(), result_store=_store(args), tracer_factory=tracer_factory_from_env()
    )
    service = SplitService(pipelines)
    if args.cmd == "serve":
        import uvicorn  # optional extra, imported lazily

        from docsplit.clients.api import create_app

        runs = None
        if os.environ.get("SUPABASE_URL"):  # web mode: Supabase auth/storage/db behind /v1/runs
            from docsplit.clients.runs import Supabase, runs_router

            runs = runs_router(service, Supabase(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"]))
        uvicorn.run(create_app(service, runs=runs), host=args.host, port=args.port)
    else:
        from docsplit.clients.mcp import create_mcp

        create_mcp(service).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
