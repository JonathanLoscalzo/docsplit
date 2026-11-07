# Exposing docsplit to other systems: one codebase, many installations

> **Status.** Sections marked *Design* describe how to do something with the pieces that exist today. They are
> not implemented: there is no queue consumer, no tenant concept and no per-client allow-list in the code.
> Everything under *What exists today* is real and tested.

## What exists today

A client (CLI, HTTP, MCP) sends a `SplitRequest`:

```json
{"pipeline": "strands_ocr_llm", "packet": {...}, "checklist": {...}}
```

The only choice a request makes about *how* the work is done is the **name of a pipeline**. It cannot change a model,
a chunk size or an OCR setting per request. Those live in the pipeline YAML. So the clients do not "know how to call
every combination": they know how to call **the pipelines that were loaded**, each of which is one fixed combination.

What is loaded is decided by three things, and only these three:

| Lever | Decides | Where |
|---|---|---|
| **Installed packages** | which component names exist (`qpdf`, `strands_multimodal`, `rapidocr`, a client's own detector...) | the Python environment; plugins announce themselves through entry points ([plugins.md](plugins.md)) |
| **The pipeline directory** | which combinations are offered | `--pipelines DIR`: every `*.yaml` in it becomes a selectable pipeline |
| **The environment** | credentials, regions, model ids | environment variables and `.env`, referenced as `${VAR}` in the YAML |

Consequences worth knowing:

- All pipelines of one server run in the same process and share the same concurrency limits.
- A YAML that names a component that is not installed **stops the whole server at start-up** (`UnknownComponent`).
  It fails early and loudly, which is what you want.
- `GET /v1/pipelines` (or the MCP tool `list_pipelines`) tells a caller exactly what that installation offers.
- A plugin can register a name even if the library behind it is missing. `rapidocr` is registered by the Strands plugin
  whether or not the OCR extra is installed, and fails only on first use. So "OCR disabled" must be expressed by **not
  offering a pipeline that uses OCR**, not by hoping the name is absent.

## Several clients with different configurations

Say client 1 wants Strands with OCR, client 2 Strands without OCR, and client 3 brings its own plugin built on
LangGraph. The reliable way is **one installation per profile**: the same `docsplit` core, a different set of installed
packages and a different pipeline directory.

| | Installed | Pipeline directory offers | OCR |
|---|---|---|---|
| Client 1 | `docsplit`, `docsplit-strands[ocr]` | `strands_ocr_llm.yaml` (and the multimodal one if wanted) | available |
| Client 2 | `docsplit`, `docsplit-strands` (no `ocr` extra) | `strands_multimodal.yaml`, and a text pipeline whose extract stage is `pdfium` alone | not offered: no pipeline uses it |
| Client 3 | `docsplit`, `client3-docsplit-langgraph` | pipelines that use its own detector | its choice |

Each row is a container image (or virtual environment) plus a directory of YAML files. The profile *is* the image: a
client cannot reach a pipeline that is not in its directory, and cannot use a component that is not installed.

Why separate installations rather than one big server with switches:

- **Dependency conflicts.** Client 3's LangGraph version may not agree with the Strands one. Plugins share one Python
  environment, so incompatible dependencies need separate environments anyway.
- **Credentials and data.** Each client can run with its own cloud role, region, model and quota. A model id or a profile
  is just an environment variable of that installation.
- **Blast radius.** A broken plugin breaks start-up of that installation only ([plugins.md](plugins.md#things-to-know)).
- **Limits.** Concurrency limits are per process. A heavy client should not starve a light one.

A single shared server with several clients is possible (one directory with all the YAMLs), but then every client can name
every pipeline. That needs an allow-list, which does not exist yet (see below).

### Writing client 3's plugin (design)

The plugin is an ordinary detector whose body runs a LangGraph graph. Nothing in the core knows about LangGraph.

```python
class LangGraphSplitDetector:
    name = "langgraph_split"
    version = "1"
    needs = frozenset({"packet", "checklist", "page_texts"})
    provides = frozenset({"result"})

    def __init__(self, *, model_id: str) -> None:
        self.graph = build_graph(model_id)          # the client's compiled StateGraph

    async def run(self, state: State, ctx: Context) -> StageResult:
        async with ctx.limits("llm"):                # respect the shared model limit
            out = await self.graph.ainvoke(to_graph_input(state))
        result = SplitResult(documents=[...], unmatched=[...])   # map the graph output
        return StageResult(
            update={"result": result},
            metrics=Metrics(llm_calls=out["calls"], tokens_in=out["tokens_in"], tokens_out=out["tokens_out"]),
        )
```

```toml
[project.entry-points."docsplit.detectors"]
langgraph_split = "client3_docsplit_langgraph:LangGraphSplitDetector"
```

```yaml
- detect: {use: chunked, chunk_size: 40, inner: {use: langgraph_split, model_id: "${CLIENT3_MODEL}"}}
```

The client keeps the optimizer, extraction, chunking, validation, metrics, records and evaluation that already exist, and
replaces only the part it wants to own. Their strategy can then be scored with the same harness as the others.

## Consuming messages from a queue (design)

A queue consumer is a **fourth client**: it parses a message into a `SplitRequest`, calls `SplitService.split`, and
publishes or stores the result. It contains no pipeline logic, exactly like the CLI, HTTP and MCP clients, so it can live
in its own package.

```text
producer ──▶ [ docsplit.split ]  ──▶ worker (SplitService) ──▶ [ docsplit.results ]
              request queue            one installation             reply queue / object storage
```

An illustrative sketch (not tested; adapt it to the broker library you choose):

```python
service = SplitService(load_pipelines(PIPELINES_DIR, default_registry(), result_store=store))

@broker.subscriber("docsplit.split")        # message body = a SplitRequest as JSON
@broker.publisher("docsplit.results")
async def handle(request: SplitRequest) -> RunResult:
    return await service.split(request)
```

What to decide before putting this in production:

| Concern | Guidance |
|---|---|
| **Which configuration handles a message** | The `pipeline` field of the message. With one installation per profile, route each client to its own queue (or routing key) so only the worker that offers those pipelines receives them. |
| **Back-pressure** | Set the consumer's prefetch near the pipeline limits (model calls are bounded by the `llm` limit). More in-flight messages than that just wait inside the process. |
| **Failures** | A failed run is a normal result (`status: failed` with the error), not an exception. Decide whether to publish it, retry it or dead-letter it. Reserve exceptions for infrastructure problems. |
| **Redelivery** | Queues deliver at least once. Put a request id in the message and make the handler idempotent, or you will pay twice for the same packet. |
| **Files** | `packet.uri` is a path on the worker's disk. Across machines use object-storage references and add a stage that fetches them into a temporary file (the `io` limit is reserved for that). Never accept arbitrary paths from a queue you do not control. |
| **Results** | Publish the `RunResult` for small replies, or save the record to storage and publish only its location (`record_path`). |
| **Long runs** | A run takes seconds to minutes. Check the broker's acknowledgement timeout, and acknowledge after the result is published. |

## One server, several tenants (design)

If a shared installation is acceptable, add a policy layer in `SplitService`, not in each client: a mapping from caller
(a tenant id from the token or the queue) to the pipeline names it may use, checked before `pipeline.run`. Unknown or
forbidden names return the same error as a missing one (`404`), so a client cannot probe what exists. Authentication,
quotas and per-tenant credentials are then your job too, which is the main reason separate installations are simpler.

## What is and is not implemented

| Capability | Status |
|---|---|
| Choose a pipeline by name per request (CLI, HTTP, MCP) | implemented |
| Offer a set of pipelines per installation (directory + installed packages) | implemented |
| Plugins that add detectors, extractors, optimizers, OCR engines, models | implemented |
| List what an installation offers (`/v1/pipelines`, `list_pipelines`) | implemented |
| Queue consumer (RabbitMQ or other) | not implemented |
| Tenants, allow-lists, authentication, quotas | not implemented |
| Per-request overrides of model, chunk size or OCR | not implemented (by design: use a pipeline) |
| Fetching `packet.uri` from object storage | not implemented |
| Reporting a plugin that failed to load instead of stopping | not implemented |
