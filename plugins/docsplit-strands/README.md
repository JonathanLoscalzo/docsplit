# docsplit-strands

Two independent split strategies for [docsplit](../../README.md), built on
[Strands Agents](https://strandsagents.com). They plug in through entry points; nothing in the
core knows about them.

| Strategy | Detector | Pipeline | What the model sees |
|---|---|---|---|
| Multimodal | `strands_multimodal` | `pipelines/strands_multimodal.yaml` | images of the pages |
| OCR + text LLM | `strands_ocr_llm` | `pipelines/strands_ocr_llm.yaml` | text layer, OCR on weak pages |

Both pipelines start with `optimize: chain [pdfcpu, qpdf]` and end with the coverage validator.
Long packets are split into windows by the core `chunked` stage, one fresh Strands agent per
window (Strands agents are stateful and reject concurrent calls).

## Configure

Copy `.env.example` to `.env` at the repo root (it is gitignored). The CLI loads it:

```bash
AWS_PROFILE=...           # picked up by boto3, never stored in YAML
AWS_REGION=us-east-2
DOCSPLIT_MULTIMODAL_MODEL_ID=...   # Bedrock model / inference profile that accepts images
DOCSPLIT_TEXT_MODEL_ID=...
```

Other providers: `model: {provider: gemini|openai|anthropic|litellm|ollama, model_id: ...}` (install
`strands-agents[<provider>]`; credentials come from that SDK's usual env vars).

## Run

```bash
aws sso login --profile "$AWS_PROFILE"          # once per session

# the bundled example packet with each strategy (swap in your own PDF + checklist)
uv run docsplit split examples/packet/packet.pdf --checklist examples/packet/checklist.json \
    --pipeline plugins/docsplit-strands/pipelines/strands_multimodal.yaml
uv run docsplit split examples/packet/packet.pdf --checklist examples/packet/checklist.json \
    --pipeline plugins/docsplit-strands/pipelines/strands_ocr_llm.yaml

# compare both on a golden dataset of real PDFs (see the dataset format in the root README)
uv run docsplit eval plugins/docsplit-strands/pipelines/*.yaml --dataset examples/packet/dataset.json --save-results

# serve both as an API
uv run docsplit serve --pipelines plugins/docsplit-strands/pipelines
```

Run the commands from the repo root: the CLI loads `.env` from the working directory. The demo
`examples/dataset.json` is synthetic (no PDF behind it), so it cannot drive these strategies;
use `examples/packet/dataset.json` (a real, generated PDF) or your own.

What each run does: `qpdf`/`pdfcpu` shrink the file (a missing tool is reported, never fatal),
long packets are cut into windows (30 pages for multimodal, 60 for text), one Strands agent per
window answers through a structured-output tool, and the coverage validator checks that every page
is accounted for. Every run is saved to `tmp/result_<run_id>_<timestamp>.json`.

Tune a strategy in its YAML (`scale`, `image_format`, `chunk_size`, `attempts`, `pricing`, or
another `model`). `pricing: {input_per_mtok: ..., output_per_mtok: ...}` makes `cost_usd` non-zero.

## Notes

- OCR is optional: `uv sync --extra ocr` installs RapidOCR (ONNX, CPU).
- `tests/` use the real Strands `Agent` with a scripted model: no network, no credentials.
