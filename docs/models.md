# Models, providers and OCR

## What "a model" is here

Two levels exist, on purpose:

1. **A generic port**, `docsplit.core.llm.LLM`: one method, `complete(request) -> response`. The detectors
   `multimodal` and `ocr_llm` take any implementation through their `llm:` parameter. This is how the simulated
   models work and how you would wrap a provider SDK yourself.
2. **Self-contained strategies** in the plugin `docsplit-strands`: the detectors `strands_multimodal` and
   `strands_ocr_llm` build a [Strands Agents](https://strandsagents.com) agent from a `model:` parameter and use
   its structured output. They are independent of the port; you can use either style.

```python
class LLMRequest:   system, user, pages (page numbers to attach as images), packet_uri, context
class LLMResponse:  data (parsed JSON), tokens_in, tokens_out, tokens_thinking, cost_usd, model
class LLM(Protocol): async def complete(self, request) -> LLMResponse
```

## Simulated components (`fake_*`)

`fake_text`, `fake_vision`, `fake_ocr` and `fake_shrink` exist so the whole system runs with no keys and no
network. Their tokens, costs and accuracy are **made up** to show the shape of the trade-offs: vision reads the
true label of each page, text depends on page quality. Never read their numbers as a benchmark.

## The Strands strategies

| | `strands_multimodal` | `strands_ocr_llm` |
|---|---|---|
| Input to the model | rendered images of the window's pages, each preceded by a `Page N:` label | text of the window's pages with `[page N] (source, quality)` headers |
| Needs `page_texts` | no | yes (run an `extract` stage first) |
| Cost driver | image tokens grow with page count and `scale` | text tokens grow with characters per page (`max_chars_per_page`) |
| Blind spots | resolution too low to read small print | poor OCR; anything that is not text (stamps, signatures) |

How a call works:

1. The detector builds the content (checklist + pages) and a system prompt (versioned, see below).
2. `run_split` creates a **fresh agent** for each call. Strands agents keep conversation history and reject
   concurrent calls, so sharing one agent between parallel windows would be a bug.
3. The agent is invoked with `structured_output_model=SplitOutput`: the model answers through a tool whose schema
   is `documents` + `unmatched`. Strands validates it.
4. If it still cannot produce a valid answer, the detector retries up to `attempts` times, appending the error.
5. Token usage reported by the provider becomes the stage metrics. `cost_usd` is computed only if you set
   `pricing: {input_per_mtok: ..., output_per_mtok: ...}` (prices per million tokens; docsplit does not know
   prices).

Parameters: see [stages.md](stages.md#detect). Images: `scale` 1.0 is 72 dpi; raise it for small print and pay in
tokens. `image_format: jpeg` is much smaller than `png`.

### `model:` in YAML

```yaml
model:
  provider: bedrock          # bedrock | anthropic | gemini | openai | litellm | ollama
  model_id: ${DOCSPLIT_MULTIMODAL_MODEL_ID}
  region_name: ${AWS_REGION:-us-east-2}     # any other key goes to the provider's constructor
```

`provider` defaults to `bedrock`. Providers other than Bedrock need their extra: `pip install
'strands-agents[gemini]'` (or `openai`, `anthropic`, `litellm`, `ollama`), and credentials come from that SDK's
usual environment variables. From Python you can pass a ready Strands model object instead of the mapping.
Credentials are **never** read from or written to the YAML.

## Configuring Bedrock

Settings live in a `.env` file at the repo root (gitignored; copy [.env.example](../.env.example)). The CLI loads it
from the working directory, and real environment variables win over it.

| Variable | Meaning |
|---|---|
| `AWS_PROFILE` | The AWS profile boto3 will use (SSO profiles work) |
| `AWS_REGION` | Region of the Bedrock runtime |
| `DOCSPLIT_MULTIMODAL_MODEL_ID` | Model or inference profile for the multimodal strategy (must accept images) |
| `DOCSPLIT_TEXT_MODEL_ID` | Model or inference profile for the text strategy |

```bash
aws sso login --profile "$AWS_PROFILE"                      # sessions expire
aws sts get-caller-identity --profile "$AWS_PROFILE"        # is the session valid?
aws bedrock list-inference-profiles --region "$AWS_REGION" \
    --query "inferenceProfileSummaries[].inferenceProfileId" --output text   # valid model ids
```

Use the ids from that list (e.g. an id with a `us.` or `global.` prefix is a cross-region inference profile).
Access to a model can also require enabling it in the Bedrock console for the account.

> **Data leaves your machine.** The strategies send page images or page text to the provider you configure. Do
> not point them at documents you may not share with that account.

## OCR

`ocr_fallback` calls an **OCR engine**, any object with `async read(packet, page_number) -> PageText`.

- `rapidocr` (extra `ocr`): renders the page with pdfium and reads it with [RapidOCR](https://github.com/RapidAI/RapidOCR)
  (ONNX, CPU, models ship inside the wheel). The page's `quality` is the mean recognition confidence. The engine is
  loaded once, lazily.
- To add another engine (Tesseract, a cloud OCR...) see [extending.md](extending.md#add-an-ocr-engine).

When is OCR needed? Only for pages with no usable text layer (scans). Check first: a PDF whose text layer is
fine never triggers it. A text-first pipeline (`pdfium` then `ocr_fallback`) pays OCR only where needed.

## Prompts are versioned and immutable

System prompts live in dictionaries keyed by version (`docsplit.stages.prompts.PROMPTS` and
`docsplit_strands.prompts.SYSTEM_PROMPTS`). To change a prompt, **add a new key** (`v2`) and select it with
`prompt: v2`; never edit a published one. That is what lets you compare versions on the same dataset and know that
an old record still means what it meant. See [evals.md](evals.md).

All prompts tell the model to use global page numbers, only checklist ids, to put leftovers in `unmatched`, and
that every page belongs to exactly one document or to `unmatched`. That last rule matters: if your ground truth
lets one page belong to two documents, the model's answer will differ from it by design.

## Concurrency and limits

Model calls run under the `llm` semaphore (default 4 at once per pipeline), CPU work (rendering, OCR, optimizer
processes) under `cpu` (default 2). Windows of one packet and different packets share the same limits, so total
load stays bounded however many runs are in flight.
