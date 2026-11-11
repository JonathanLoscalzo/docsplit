# Extending docsplit

Everything pluggable follows the same recipe: **implement a small protocol, register a name, use the name in YAML**.

| You want to add | Implement | Register under kind |
|---|---|---|
| a step (any kind) | `Stage` (`name`, `version`, `needs`, `provides`, `async run`) | `optimizer`, `extractor`, `detector`, `validator` |
| a model provider for `multimodal` / `ocr_llm` | `LLM` (`async complete`) | `llm` |
| an OCR engine | `OcrEngine` (`async read`) | `ocr_engine` |
| a tracing backend | `Tracer` (`span`, `finished_spans`) | passed as `tracer_factory=` |
| a different execution model | `Runner` (`async run_many`) | used by the harness |

## Write a stage

A stage reads fields of the state and returns updates, metrics and notes. The full, tested example is
[examples/custom_stage/title_regex.py](../examples/custom_stage/title_regex.py): a detector that needs no model, it
matches titles in the page text.

```python
class TitleRegexDetector:
    name = "title_regex"
    version = "1"
    needs = frozenset({"packet", "checklist", "page_texts"})  # what it reads
    provides = frozenset({"result"})  # what it writes

    def __init__(self, *, patterns: dict[str, str]) -> None:  # YAML keys beside `use` land here
        ...

    async def run(self, state: State, ctx: Context) -> StageResult:
        ...  # build a SplitResult
        return StageResult(
            update={"result": SplitResult(documents=documents, unmatched=unmatched)},
            metrics=Metrics(pages=len(labels)),
            notes={"matched_pages": 12},
        )
```

Rules of the road:

- **Constructor parameters are keyword-only** and are exactly the YAML keys next to `use`.
- **Return updates; never mutate the state.** The pipeline applies `update` to the state.
- **Do not time yourself or emit telemetry.** The pipeline sets `duration_s`, makes the span and builds the report.
  Fill the `Metrics` fields that are true for your stage and leave the rest at 0.
- **Declare `needs` / `provides` truthfully.** The pipeline uses them to refuse impossible pipelines at build time.
- **Page numbers are global**, even when `state.window` is set (a window is a sub-range the caller wants you to
  look at; `state.window or (1, state.packet.page_count)`).
- **Never block the event loop.** CPU work, file work and libraries without async go through `asyncio.to_thread`;
  subprocesses use `asyncio.create_subprocess_exec` with a timeout.
- **Respect the shared limits**: `async with ctx.limits("llm"):` around model calls, `ctx.limits("cpu")` around heavy
  work.
- **Do not trust external tools or models.** Validate what comes back (size, page count, schema) and handle failure;
  an optimizer must degrade to "kept the original", not raise.
- **Temporary files**: register a cleanup with `ctx.on_cleanup(fn)` and the pipeline will run it when the run ends.
- **Wrapper stages** (like `chunked`) take another stage as a parameter and delegate; sum the metrics you wrap.

## Register it

In code (tests, scripts):

```python
from docsplit.pipeline.defaults import default_registry

registry = default_registry()
registry.register("detector", "title_regex", TitleRegexDetector)
pipeline = Pipeline.from_yaml(Path("examples/custom_stage/title_regex.yaml"), registry)
```

As an installable plugin (what `docsplit-strands` does), so the CLI picks it up with no code changes. How the
discovery works, step by step and with its pitfalls: [plugins.md](plugins.md).

```toml
# your package's pyproject.toml
[project.entry-points."docsplit.detectors"]
title_regex = "my_package.detectors:TitleRegexDetector"
```

Entry point groups: `docsplit.optimizers`, `docsplit.extractors`, `docsplit.detectors`, `docsplit.validators`,
`docsplit.llms`, `docsplit.ocr_engines`. Names must be unique per kind. In this repository a plugin can live under
`plugins/<name>/` (a uv workspace member); see `plugins/docsplit-strands` for the layout.

## Test it

- Unit-test the stage directly: build a `State`, call `await stage.run(state, ctx)` with a small `Context`
  (`Context(run_id="t", tracer=InMemoryTracer(), limits=Limits())`), assert on `update`, `metrics`, `notes`.
- Test it inside a pipeline with `Pipeline.build(PipelineSpec.from_dict({...}), registry)` and assert on the
  `RunResult`.
- For model-based stages never hit the network: use the simulated `fake_*` components, or for Strands a scripted
  model ([plugins/docsplit-strands/tests/fake_model.py](../plugins/docsplit-strands/tests/fake_model.py)) that runs
  the real `Agent` and replaces only the LLM call.
- Evaluate the strategy on a dataset ([evals.md](evals.md)) before trusting it.

The architecture test (`tests/test_architecture.py`) fails if a layer imports upward or a stage imports a sibling
stage module. Shared helpers go in a module whose name starts with an underscore (`_common.py`).

## Add a model provider (the generic way)

```python
class MyLLM:
    async def complete(self, request: LLMRequest) -> LLMResponse:
        # call your provider; request.user is the prompt, request.pages lists pages to attach,
        # request.packet_uri points at the PDF. Return JSON matching the split schema in `data`.
        return LLMResponse(data={...}, tokens_in=..., tokens_out=..., model="my-model")


registry.register("llm", "my_llm", MyLLM)  # then:  detect: {use: ocr_llm, llm: {use: my_llm}}
```

The `ocr_llm` and `multimodal` detectors already handle validation and retries around it. For Strands-supported
providers you do not need this: set `model: {provider: ...}` on the `strands_*` detectors.

## Add an OCR engine

```python
class MyOcr:
    async def read(self, packet: Packet, number: int) -> PageText:
        png = (await asyncio.to_thread(pdfium.render_pages, packet.uri, [number], scale=2.0))[0]
        text, confidence = await asyncio.to_thread(my_engine, png)  # blocking call off the loop
        return PageText(number=number, text=text, quality=confidence, source="ocr")


registry.register(
    "ocr_engine", "my_ocr", MyOcr
)  # extract: {use: ocr_fallback, base: {use: pdfium}, engine: {use: my_ocr}}
```

`docsplit.core.pdfium` holds the process-wide lock that PDFium needs (it is not thread-safe); use its helpers rather
than calling pypdfium2 yourself.

## Add an optimizer

An optimizer for another command-line tool is a few lines (see `QpdfOptimizer`):

```python
class MyToolOptimizer(CommandOptimizer):
    name = "mytool"

    def __init__(self, *, binary: str = "mytool", **kwargs):
        super().__init__(command=[binary, "--in", "{input}", "--out", "{output}"], ok_codes=(0,), **kwargs)
```

It inherits timeout handling, output validation, temp-dir cleanup and metrics. Put it in a `chain` with the others.

## Plug in a tracer

There is already an OpenTelemetry adapter and a composite one ([observability.md](observability.md)); write your own only for something else.

```python
class MyTracer:
    @asynccontextmanager
    async def span(self, name: str, **attrs) -> AsyncGenerator[Span, None]:
        span = Span(id=..., name=name, parent=None, start=time.perf_counter(), attrs=dict(attrs))
        try:
            yield span
        finally:
            # span.attrs now also holds the stage metrics (tokens, bytes...): export here
            my_backend.send(name, span.attrs)

    def finished_spans(self) -> list[dict]:
        return []  # spans were shipped elsewhere; RunResult.spans stays empty


pipeline = Pipeline.from_yaml(path, registry, tracer_factory=MyTracer)  # one tracer per run
```

Parent/child relations are your adapter's job: keep the current span in a `contextvars.ContextVar` (the in-memory
tracer shows how), since chunks run in parallel tasks. For OpenTelemetry-compatible backends (Langfuse accepts
OTLP), one OpenTelemetry-based adapter covers them all.

## Run somewhere else (queues, workflow engines)

`Runner.run_many(pipeline, jobs)` is the seam. The in-process runner uses asyncio. A runner that enqueues stage
executions or schedules a durable workflow can replace it without touching stages, harness or clients because the
state and results are serializable, files are passed by reference, and stages should be idempotent. This is a
design direction, not something implemented today.

## Checklist before opening a PR

- [ ] The stage declares `needs` / `provides` correctly and returns metrics.
- [ ] External output is validated; failure degrades gracefully.
- [ ] Blocking work is off the event loop; model calls go through `ctx.limits("llm")`.
- [ ] Tests cover the happy path and one failure; `uv run pytest` passes.
- [ ] `uv run ruff format && uv run ruff check && uv run pyright && uv run ty check src plugins tests` pass.
- [ ] Docs updated if you added a parameter or a built-in ([stages.md](stages.md)).
