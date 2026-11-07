# Concepts

## The problem

A scanned or merged PDF holds several documents back to back: a cover, two forms, an annex. Someone
needs each document separately and labelled. Splitting it is "find where each one starts and ends and
say which one it is". `docsplit` does it with a pipeline of small steps, usually with a language model
in the middle.

## The nouns

| Term | What it is |
|---|---|
| **Packet** | The PDF to split: an `id`, a `uri` (path to the file), `page_count`, `size_bytes`. Big payloads travel by reference, never by value. |
| **Checklist** | What you expect to find: a list of items `{id, name}`. The model must answer with *your* ids, never free text. Items may also carry `max_pages` and `required`. |
| **Page text** | The text of one page: `number`, `text`, `quality` (0 to 1) and `source` (`text_layer` or `ocr`). |
| **SplitResult** | The answer: `documents` (`item_id`, `page_start`, `page_end`), `unmatched` pages with a reason (covers, separators), and `violations` found by the validator. |

Page numbers are always **global** (1-based, in the whole packet), even when a stage works on a window.

## The moving parts

| Term | What it is |
|---|---|
| **Stage** | One step. It reads fields of the state, returns updates plus its metrics. Kinds: `optimize`, `extract`, `detect`, `validate`. |
| **State** | The only thing that flows between stages: packet, checklist, page texts, result. A stage returns `update={"field": value}` and the pipeline applies it. |
| **Pipeline** | An ordered list of stages, built from a YAML file. It checks that every stage's inputs exist, runs them, measures them and handles failures. |
| **Run** | One execution of a pipeline over one packet. Produces a `RunResult` (what clients get) and optionally a saved `RunRecord` (a JSON file). |
| **Registry** | Maps a name like `qpdf` to the class that implements it. Plugins add names through Python entry points. |
| **Harness** | Runs pipelines over a dataset with known answers and scores them. It knows only `Pipeline.run`, never a concrete stage. |
| **Service / clients** | `SplitService` is the single entry point. The CLI, the HTTP API and the MCP server are thin wrappers over it. |

## One run, step by step

```mermaid
flowchart LR
  P[Packet + checklist] --> O[optimize]
  O --> E[extract]
  E --> D[detect]
  D --> V[validate]
  V --> R[RunResult]
  R --> S[(record JSON)]
```

1. **optimize** (optional): shrinks the PDF with external tools (`pdfcpu`, `qpdf`). The next stages read the
   smaller file. If nothing helps, the original is kept.
2. **extract** (optional): gets the text of every page. Reads the PDF text layer; where a page has little or
   no text, runs OCR on that page only.
3. **detect**: the actual split. A model reads the page images or the page texts and returns documents mapped to
   your checklist ids. For long packets it works in windows of N pages and merges the edges.
4. **validate**: checks the answer is structurally sane (every page accounted for, no overlaps, known ids...).
5. After the last stage the pipeline totals the metrics, builds the `RunResult`, and (if a result store is
   configured) writes the record to disk. Temporary files made during the run are then deleted.

A stage can be **skipped** by a condition, and a stage that raises makes the run **fail** cleanly: you get a
`RunResult` with `status: failed` and the error, never an exception.

## Glossary of the YAML you will see

```yaml
stages:
  - optimize:                   # the kind of step
      use: chain                # WHICH implementation of that kind
      target_mb: 15             # any other key is a parameter of that implementation
      stages: [{use: pdfcpu}, {use: qpdf}]
      when: "size_mb > 20"      # optional condition (reserved key)
```

| Word | Meaning |
|---|---|
| **kind** | The key at the start of a step: `optimize`, `extract`, `detect`, `validate`. It decides which family of implementations `use` is looked up in. |
| **`use`** | The name of the implementation to build, as registered in the registry (`qpdf`, `pdfium`, `chunked`, `strands_multimodal`...). Every other key next to it is passed to that implementation's constructor. `use` also appears inside nested components. |
| **`when`** | A condition checked before the step runs, e.g. `size_mb > 20`. If false the step is skipped and recorded as skipped. |
| **`chain`** | An optimizer that tries several optimizers (`stages: [...]`) in order on the original file and keeps the **smallest valid** result. With `target_mb` it stops as soon as the best result is small enough; if all fail it keeps the original. |
| **`chunked`** | A detector that wraps another detector (`inner:`). If the packet has more pages than `chunk_size`, it cuts it into windows of that many pages, runs the inner detector on each window **concurrently**, and merges documents that straddle a window edge. Short packets pass straight through. |
| **`inner` / `base` / `engine` / `llm` / `stages`** | Parameters that hold *other components* (each with its own `use`). `chunked.inner` is a detector, `ocr_fallback.base` an extractor, `ocr_fallback.engine` an OCR engine, `ocr_llm.llm` a model adapter, `chain.stages` a list of optimizers. |
| **`needs` / `provides`** | Which state fields a stage reads and writes. The pipeline refuses to build if a stage needs something no earlier stage provides. |
| **window** | The page range a detector is currently working on (set by `chunked`). |
| **digest** | A short hash of the pipeline configuration stored with every result, so a result can be tied to the exact config that produced it. |
| **span** | A timed trace entry (`optimize:qpdf`, `chunk`, `strands.invoke`...). Spans nest and are saved with the run. |
| **limits** | Shared semaphores (`llm`, `cpu`, `io`) that bound how many model calls and CPU jobs run at once, across all runs of a pipeline. |

Continue with [architecture.md](architecture.md) or jump to [pipelines.md](pipelines.md).
