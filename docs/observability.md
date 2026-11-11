# Observability: spans, OpenTelemetry and keeping content out

Every run produces a tree of **spans** (timed, nested records of work). By default they are kept in memory and saved in
the run record ([metrics-and-records.md](metrics-and-records.md)). They can also be exported through OpenTelemetry to a
backend (Langfuse, Jaeger, Grafana...), at the same time, and the spans Strands creates for its own agents nest inside ours.

## What a run looks like

A real run of the multimodal Strands pipeline on a 6-page packet, exported to the console:

```text
pipeline
  optimize:chain
  detect:chunked                       docsplit.tokens_in 4884 · tokens_out 185
    render
    strands.invoke                     docsplit.model <model id> · tokens_in 4884 · tokens_out 185 · stop_reason
      invoke_agent Strands Agents      gen_ai.usage.input_tokens 4884 · output_tokens 185     (created by Strands)
        execute_event_loop_cycle
          chat                         gen_ai.usage.* · request duration                       (the model request)
          execute_tool SplitOutput                                                            (structured output)
  validate:coverage
```

- `pipeline`, `<kind>:<use>` and `chunk` / `render` / `ocr.read` spans come from docsplit.
- `llm.complete` (generic detectors) and `strands.invoke` (Strands detectors) are the **LLM span**. They carry the model,
  `tokens_in`, `tokens_out` and, for Strands, `stop_reason`, plus the attempt number. Before this, the tokens were only on
  the stage span.
- The step spans also carry the step's metrics (`tokens_in`, `bytes_out`, `pages`, `models`...).
- Spans with a name like `invoke_agent`, `chat` and `execute_tool` are created **by Strands**, not by docsplit, and use the
  OpenTelemetry GenAI naming. They only exist when OpenTelemetry tracing is enabled.

## Configuration

Set in the environment or in `.env`; the CLI reads it for every command.

| Variable | Values | Meaning |
|---|---|---|
| `DOCSPLIT_TRACING` | any of `memory`, `otlp`, `console`, comma-separated. Default `memory`. | `memory`: keep spans in the run result and record. `otlp`: export through OTLP. `console`: print spans (debugging). Combine them, e.g. `memory,otlp`. |
| `DOCSPLIT_TRACING_CONTENT` | `off` (default) or `on` | `off`: nothing that can hold document content is exported. `on`: export everything the libraries emit. |
| `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_EXPORTER_OTLP_HEADERS` | standard OpenTelemetry | where to send spans and how to authenticate; read by the exporter itself |
| `OTEL_SERVICE_NAME` | text, default `docsplit` | the service name shown in the backend |

Install the extra first: `uv sync --extra otel` (OpenTelemetry SDK and the OTLP/HTTP exporter).

```bash
# keep the record spans AND export to a backend
DOCSPLIT_TRACING=memory,otlp \
OTEL_EXPORTER_OTLP_ENDPOINT=https://tracing.example.com \
uv run docsplit split packet.pdf --checklist checklist.json --pipeline my_pipeline.yaml
```

The OpenTelemetry provider is installed **once, before the first agent is created**, so Strands uses it. If you build
pipelines in your own code, call `docsplit.pipeline.tracing.tracer_factory_from_env()` (or
`setup_otel_provider(...)`) at start-up and pass the result as `tracer_factory=`.

### Using several backends at once

Three independent layers allow it:

1. **docsplit tracers.** `CompositeTracer([...])` sends every span to several tracers. `memory,otlp` is exactly that: one
   in-memory tracer (for the saved record) and one OpenTelemetry tracer.
2. **OpenTelemetry exporters.** The provider accepts several exporters (`otlp,console`, or your own processors).
3. **One tree.** docsplit's spans and Strands' spans share the OpenTelemetry context, so they appear as one trace.

### Langfuse

Langfuse can ingest OpenTelemetry traces over OTLP, so no Langfuse-specific code is needed: point the exporter at its
OTLP endpoint and give it the project keys as an authorization header (see Langfuse's documentation for the exact URL and
header format of your version). This has **not** been tested against a real Langfuse instance here; what was tested is
the OTLP export path and the span tree above with an in-memory exporter. Strands changes how it records content when the
endpoint contains "langfuse"; the content filter below covers that mode too.

## Keeping document content out (read this before exporting)

Libraries that trace LLM calls record **what was sent and received**. Strands, by default, attaches the system prompt, the
user messages and the model's answer to its spans as events (and as attributes in other modes). Those contain page text
and answers. Sending that to a cloud tracing service means sending your documents there.

docsplit therefore filters what it exports. With `DOCSPLIT_TRACING_CONTENT=off` (the default) every exporter is wrapped
by `ContentRedactingExporter`, which:

- **removes** all span events (prompts, answers and exception messages travel as events);
- **removes** attributes that hold messages or tool inputs/outputs: `gen_ai.input.*`, `gen_ai.output.*`,
  `gen_ai.prompt*`, `gen_ai.completion*`, `gen_ai.system_instructions`, `gen_ai.tool.call.arguments`,
  `gen_ai.tool.call.result`;
- **removes** the status description, since error texts can quote content;
- **keeps** names, timings, parent/child links, token usage (`gen_ai.usage.*`), model names and the `docsplit.*` metrics.

This is tested by a scan for known text of the prompt, the pages and the answer across all exported spans in three modes
(events, attributes, and a Langfuse-looking endpoint): with the filter on, none is found; with it off, it is found, so the
scan itself is valid. Not verified: whether image bytes travel in the events when content is on.

Things the filter does not hide: the **packet id** (exported as `docsplit.packet`), the model name and the checklist size
implied by token counts. Use neutral packet ids. Turn `DOCSPLIT_TRACING_CONTENT=on` only for a backend you fully control,
such as a self-hosted one, and never with documents you may not share.

## Custom tracers

The port has two methods, `span(name, **attrs)` and `finished_spans()`. Writing your own adapter, and what to keep in mind
about parent/child relations under parallel windows: [extending.md](extending.md#plug-in-a-tracer).
