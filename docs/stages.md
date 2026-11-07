# Built-in stages

For each stage: the parameters you can set in YAML (see [pipelines.md](pipelines.md)), what it needs and
provides in the state, and what it reports. How reports are stored: [metrics-and-records.md](metrics-and-records.md).

`needs` / `provides` use state field names: `packet`, `checklist`, `page_texts`, `result`.

## optimize

Shrinks the PDF with external tools. Optimizing is **opportunistic**: it can never make a run fail. Whatever a
tool does, its output is checked before it is accepted:

| Check | Status when it fails |
|---|---|
| the tool is installed | `missing` |
| it finished before the timeout | `timeout` |
| it exited with an accepted code | `exit_<code>` (or `os_error`) |
| it wrote the output file | `no_output` |
| the file is smaller than the original | `grew` |
| the page count is unchanged (when pypdfium2 is installed) | `page_mismatch` / `unreadable` |

The output goes to a private temporary directory that is **deleted when the run ends** (even if it fails or is
cancelled). The accepted file replaces `packet.uri` and `packet.size_bytes` for all later stages.

| `use` | Parameters | Notes |
|---|---|---|
| `noop` | none | Does nothing; reports `status: noop`. |
| `command` | `command` (argv list with `{input}` and `{output}`), `timeout_s` (120), `ok_codes` ((0,)), `check_pages` (auto), `runner`, `page_counter` | Generic wrapper for any tool. |
| `qpdf` | `binary` ("qpdf"), plus the `command` options | Preset. Exit code 3 ("warnings, output written") is accepted. |
| `pdfcpu` | `binary` ("pdfcpu"), plus the `command` options | Preset. Optional tool: if it is not installed the status is `missing`. |
| `chain` | `stages` (list of optimizers), `target_mb` | Runs each on the **original** file, keeps the smallest valid result. Stops early once the best is `<= target_mb`. If all fail, keeps the original. |
| `fake_shrink` | `ratio` (0.6) | Demo only: pretends to compress; touches no file. |

`check_pages` defaults to "on if pypdfium2 is installed".

- needs `packet`, provides `packet` (except `noop`).
- Metrics: `bytes_in` / `bytes_out` **only when a result was accepted**. If nothing was accepted both are 0.
- Notes: `status`; for `chain` also `attempts` (`[{use, status, size_bytes}]`) and `winner`.

## extract

Gets the text of every page into `page_texts`.

| `use` | Parameters | Notes |
|---|---|---|
| `inline` | none | Reads pages attached to `packet.meta["pages"]`. For tests and demos with synthetic data. |
| `pdfium` | none | Reads the PDF text layer with pypdfium2 (extra `pdf`). Quality is a cheap proxy: share of printable characters, 0 for an empty page. |
| `ocr_fallback` | `base` (an extractor), `engine` (an OCR engine), `min_quality` (0.6) | Runs `base`, then runs the OCR engine **only on pages whose quality is below `min_quality`**, concurrently, and replaces those pages (`source: ocr`). |

- needs `packet`, provides `page_texts`.
- Metrics: `pages` (pages read, counted once). Notes of `ocr_fallback`: `ocr_pages` (the page numbers sent to OCR).
- OCR engines: `rapidocr` (extra `ocr`, `scale` 2.0 = render at 144 dpi) and `fake_ocr` (demo).

## detect

The split itself. Always returns a `SplitResult` in `result`.

| `use` | Needs | Parameters | What the model sees |
|---|---|---|---|
| `multimodal` | packet, checklist | `llm`, `prompt` ("v1"), `attempts` (2) | Pages attached as images, through a generic `LLM` adapter |
| `ocr_llm` | packet, checklist, page_texts | `llm`, `prompt`, `attempts`, `max_chars_per_page` (1500) | Page texts with global `[page N]` markers |
| `strands_multimodal` | packet, checklist | `model`, `prompt`, `attempts`, `scale` (1.0), `image_format` ("jpeg"), `pricing` | Rendered page images via Strands |
| `strands_ocr_llm` | packet, checklist, page_texts | `model`, `prompt`, `attempts`, `max_chars_per_page`, `pricing` | Page texts via Strands |
| `chunked` | same as `inner` | `inner` (a detector), `chunk_size` (50) | Wrapper, see below |

`multimodal` / `ocr_llm` take an `llm:` adapter (a component implementing the `LLM` protocol, e.g. the
simulated `fake_text`). The `strands_*` detectors build their own agent from `model:` and live in the plugin.
All of them are described in [models.md](models.md).

Shared behavior:

- If the model's answer does not validate, the call is **retried up to `attempts` times**, telling the model what
  was wrong.
- Model calls run under the shared `llm` limit.
- Reported metrics: `pages`, `tokens_in`, `tokens_out`, `cost_usd` (only if `pricing` is set), `llm_calls`,
  `retries`, `models`.

### chunked

Cuts the packet into windows of `chunk_size` pages (1-N, N+1-2N...), runs `inner` on every window at once
(bounded by the `llm` limit), concatenates results and **merges edges**: two spans with the same item id and exactly
contiguous pages become one. If `page_count <= chunk_size` it just runs `inner`. Notes: `chunks`. Metrics are the
sum of all windows.

A window is passed to the inner detector through the state (`window=(start, end)`), and every page number the model
reports is global, so no re-numbering is needed. Pick `chunk_size` from your model's limits and your page weight
(30 images or 60 pages of text are the defaults in the shipped pipelines).

## validate

| `use` | Parameters | Notes |
|---|---|---|
| `coverage` | `fail_on_violation` (false) | Records violations in `result.violations`; with `true` it raises and the run fails. |

Violations it detects: a page claimed by two documents; pages not accounted for (in neither a document nor
`unmatched`); a span beyond the last page; an unknown item id; a document longer than the item's `max_pages`; a
`required` item that was not found. `max_pages` and `required` come from the checklist (use the
`{"items": [...]}` form to set them).

needs `packet`, `checklist`, `result`. Notes: `violations` (count).
