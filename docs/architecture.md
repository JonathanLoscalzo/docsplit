# Architecture

## Goals

1. Swap a strategy (multimodal vs. OCR + text, with or without optimization) by editing a config file.
2. Compare strategies on one harness with identical metadata.
3. Offer several clients (CLI, HTTP, MCP) over the same core.
4. Run in one process today and keep the shape that lets stages run elsewhere tomorrow.

## Layers

Dependencies point downwards only; `tests/test_architecture.py` fails if one points up.

```text
clients (cli, api, mcp)
   |
service ------------ harness (dataset, scoring, evaluate)
   |                      |
   +-------- pipeline (spec, build, run, runner, records) --------+
                          |
              stages (optimize, extract, detect, validate)      testing (simulated adapters)
                          |
        core (types, metrics, context, stage, llm ports, registry, pdfium)

plugins/ (e.g. docsplit-strands)  ->  depend on core; loaded through entry points
```

| Layer | Responsibility |
|---|---|
| `core` | Contracts shared by everyone: domain types, `Metrics`, `Context` (tracer, limits, cleanups), the `Stage` protocol, `LLM` / `OcrEngine` ports, the `Registry`, locked access to PDFium |
| `stages` | Built-in implementations. Independent of each other; shared helpers in `_common.py` |
| `pipeline` | `PipelineSpec` (YAML), `Pipeline` (build, validate, run, measure), `Runner`, result records |
| `harness` | Datasets, scoring, `evaluate`, `compare`. Knows `Pipeline.run`, nothing about concrete stages |
| `service` | `SplitService`: list pipelines, run one |
| `clients` | CLI, FastAPI, FastMCP: argument parsing and transport only |

## The stage contract

```python
class Stage(Protocol):
    name: str
    version: str
    needs: frozenset[str]  # State fields it reads
    provides: frozenset[str]  # State fields it writes

    async def run(self, state: State, ctx: Context) -> StageResult: ...
```

`StageResult = (update, metrics, notes)`. The pipeline applies `update` to the state, wraps the call in a span,
times it, adds the metrics to the total and records a `StageReport`. Stages do no telemetry of their own. More in
[metrics-and-records.md](metrics-and-records.md).

## Composition rules

- `when:` accepts `<fact> <op> <number>`. A conditional stage is not counted as providing its outputs.
- Wrapper stages (`chunked`, `ocr_fallback`, `chain`) take other stages as parameters and delegate.
- A stage that raises produces a `failed` `RunResult`, not an exception. A batch evaluation continues, and failed
  cases are excluded from averages (never counted as zero).
- A `Context` carries per-run cleanups. Stages register them (`ctx.on_cleanup`) and the pipeline runs them in a
  `finally`, so temporary files never outlive a run, even if it is cancelled.

## Concurrency

- `Limits` holds named semaphores (`llm`, `cpu`, `io`) **shared by every run of a pipeline**. However many packets are
  in flight, concurrent model calls and CPU jobs stay bounded. (`io` is reserved for future fetch stages.)
- Blocking work runs under `asyncio.to_thread` or `asyncio.create_subprocess_exec`; nothing blocks the event loop.
- PDFium is not thread-safe, so all use goes through one lock in `docsplit.core.pdfium`.
- Windows of a long packet and different packets run concurrently (`TaskGroup`); if one fails, the others are cancelled
  and the error surfaces cleanly as a failed run.

## Observability

See [observability.md](observability.md) for the span tree, OpenTelemetry export and the content filter.

Spans go through a `Tracer` port. The default is in-memory (spans end up in the result); another backend is plugged in with
`tracer_factory`. See [extending.md](extending.md#plug-in-a-tracer).

## Scaling out later

Move the execution, not the logic:

| Today | Later |
|---|---|
| `InProcessRunner` | a runner that enqueues stage executions or schedules a durable workflow |
| `uri` to a local path | `uri` to object storage |
| `InMemoryTracer` | the OpenTelemetry adapter (implemented; see observability.md) |

Requirements already honored: `State` and `StageResult.update` are serializable; files travel by reference;
stages should be idempotent.

## Non-goals

No persistence beyond run-record files, no authentication, no job queue. Those belong to the deployment. The simulated
models are for demos and tests only.
