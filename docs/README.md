# docsplit documentation

`docsplit` splits a long PDF that contains many documents (a "packet") into those documents, each
with its page range and a label taken from a **checklist** you provide. Its design goal is that
every step can be swapped, measured the same way and compared on the same harness.

## Read in this order

| # | Document | You learn |
|---|---|---|
| 1 | [concepts.md](concepts.md) | The vocabulary (packet, stage, pipeline, `use`, `chain`, `chunked`...) and one run, step by step |
| 2 | [architecture.md](architecture.md) | Layers, the stage contract, concurrency, how it can scale out |
| 3 | [pipelines.md](pipelines.md) | The YAML format: `use`, `when`, nested components, env variables |
| 4 | [stages.md](stages.md) | Every built-in stage: parameters, inputs/outputs, metrics, failure statuses |
| 5 | [models.md](models.md) | LLMs, Strands strategies, providers, AWS/Bedrock setup, OCR, prompts |
| 6 | [evals.md](evals.md) | How evaluation works, the metrics, comparing strategies, building a dataset |
| 7 | [metrics-and-records.md](metrics-and-records.md) | What each stage measures and what a saved run contains |
| 8 | [observability.md](observability.md) | Spans, OpenTelemetry, using several backends, and keeping document content out of exports |
| 9 | [clients.md](clients.md) | CLI, HTTP API, MCP and every environment variable |
| 10 | [deployment.md](deployment.md) | One installation per client profile, queue consumers, what is and is not implemented |
| 11 | [web-architecture.md](web-architecture.md) | The web client: diagrams, what does the split, roles/tenants today, migrations |
| 12 | [web-deploy.md](web-deploy.md) | Run the web client locally and deploy it (Supabase, Cloud Run, Vercel) |
| 11 | [plugins.md](plugins.md) | How plugins are discovered through entry points, and how to write one |
| 12 | [extending.md](extending.md) | Write your own stage, model adapter, OCR engine, tracer or runner |
| 13 | [development.md](development.md) | Tooling, tests, CI, releases |

[sequence.md](sequence.md) has the call sequence of `docsplit eval` as a diagram.

## I want to...

| Goal | Go to |
|---|---|
| Split one PDF right now | [clients.md](clients.md#split-one-pdf) |
| Know how much a step optimized or cost | [metrics-and-records.md](metrics-and-records.md) |
| Compare two strategies on my own PDFs | [evals.md](evals.md#building-a-dataset-from-your-own-pdfs) |
| Change the model or the AWS account | [models.md](models.md#configuring-bedrock) |
| Add a new strategy (with or without a model) | [extending.md](extending.md#write-a-stage) |
| Understand how a plugin gets loaded | [plugins.md](plugins.md) |
| Expose docsplit to another system, a queue, or several clients with different setups | [deployment.md](deployment.md) |
| Re-score saved runs without paying for the models again | [evals.md](evals.md#re-scoring-saved-runs-free) |
| Understand why a run failed or missed a document | [evals.md](evals.md#debugging-a-miss) |
| See LLM spans, export traces to OpenTelemetry or Langfuse, keep content private | [observability.md](observability.md) |
| Write my own tracing adapter | [extending.md](extending.md#plug-in-a-tracer) |

## Where things live

```text
src/docsplit/            the library (core, stages, pipeline, harness, service, clients)
plugins/docsplit-strands/ two strategies built on Strands Agents (own package, loaded by entry points)
examples/                pipelines, a synthetic dataset, a real generated packet, a custom-stage example
tests/                   tests for the library; plugin tests live next to the plugin
```
