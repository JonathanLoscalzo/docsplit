# Pipelines (YAML reference)

A pipeline is data: a YAML file that names the stages to run and their parameters. Changing strategy
means editing this file.

## Shape of a file

```yaml
name: my_pipeline        # optional; defaults to the file name
version: 1               # free label for you
stages:                  # ordered; each item has exactly ONE key (the kind)
  - optimize: {...}
  - extract:  {...}
  - detect:   {...}
  - validate: {...}
```

Every stage is optional, but `detect` is what produces a result. Kinds and their families:

| Kind | Family (what `use` can be) | Typical position |
|---|---|---|
| `optimize` | `noop`, `command`, `qpdf`, `pdfcpu`, `chain`, plus `fake_shrink` (demo) | first |
| `extract` | `inline`, `pdfium`, `ocr_fallback` | before a text detector |
| `detect` | `multimodal`, `ocr_llm`, `chunked`, `strands_multimodal`, `strands_ocr_llm` | middle |
| `validate` | `coverage` | last |

Details and parameters of each: [stages.md](stages.md).

## Inside a stage

```yaml
- detect:
    use: chunked                  # required: which implementation
    when: "page_count > 10"       # optional: skip condition (reserved key)
    chunk_size: 30                # every other key is a constructor parameter
    inner:                        # a parameter that is itself a component...
      use: strands_multimodal     # ...has its own `use`
      scale: 1.0
      model: {provider: bedrock, model_id: "${DOCSPLIT_MULTIMODAL_MODEL_ID}"}
```

Parameters that accept a nested component (a mapping with `use`) are `inner` (detector), `base`
(extractor), `engine` (OCR engine), `llm` (model adapter) and `stages` (a **list** of optimizers). Other
mappings, like `model:` above, are plain data passed through untouched.

## Conditions (`when`)

Format: `<fact> <operator> <number>`. No other syntax is accepted (no `and`/`or`, no code).

| Fact | Value |
|---|---|
| `size_mb` | Current packet size in MiB (after any optimizer that already ran) |
| `page_count` | Number of pages |
| `min_text_quality` | Lowest page text quality so far; **unknown (condition is false) until an extract stage ran** |

Operators: `>`, `>=`, `<`, `<=`, `==`, `!=`. A skipped stage appears in the run report with `skipped: true`.

> A conditional stage **does not count as providing** its outputs. If you put `when:` on an `extract` stage, a
> later stage that needs `page_texts` will be rejected at build time, because it might never have run.

## Environment variables inside YAML

`${NAME}` is replaced by the environment variable; `${NAME:-default}` uses the default when the variable is
unset or empty. A missing variable with no default is an error that names the variable. Substitution happens on
the values after the YAML is parsed, so a comment containing `${...}` is harmless. The expanded values are what
get stored in the run record, so a record shows the exact model ids that were used. **Put secrets in the
environment of the SDK (e.g. `AWS_PROFILE`), not in the YAML.**

## What is checked when a pipeline is built

- Every `use` must exist in the registry, otherwise the error lists the available names.
- Every stage's `needs` must be provided by an earlier **unconditional** stage (the initial state provides
  `packet` and `checklist`).
- Every `when` must parse.

Violations raise `PipelineConfigError`, `UnknownComponent` or `InvalidCondition` when you load the file, not
in the middle of a run.

## Ready-made examples

| File | Strategy |
|---|---|
| [examples/pipelines/multimodal.yaml](../examples/pipelines/multimodal.yaml) | simulated vision model (demo) |
| [examples/pipelines/ocr_llm.yaml](../examples/pipelines/ocr_llm.yaml) | text layer + simulated text model |
| [examples/pipelines/ocr_fallback_llm.yaml](../examples/pipelines/ocr_fallback_llm.yaml) | OCR only on weak pages + simulated text model |
| [plugins/docsplit-strands/pipelines/strands_multimodal.yaml](../plugins/docsplit-strands/pipelines/strands_multimodal.yaml) | real: images of the pages to a multimodal model |
| [plugins/docsplit-strands/pipelines/strands_ocr_llm.yaml](../plugins/docsplit-strands/pipelines/strands_ocr_llm.yaml) | real: text/OCR to a text model |
| [examples/custom_stage/title_regex.yaml](../examples/custom_stage/title_regex.yaml) | no model: OCR + title regexes (needs [a custom stage](extending.md)) |
