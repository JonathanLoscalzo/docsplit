# Evaluating strategies

An **eval** runs one or more pipelines over a dataset of packets whose correct split is known, scores each answer,
and reports quality next to cost and latency. It is how you decide between strategies with data instead of
impressions.

```bash
# score pipelines on a dataset (add --save-results to keep a record per run in tmp/)
uv run docsplit eval plugins/docsplit-strands/pipelines/*.yaml --dataset examples/packet/dataset.json

# paired comparison of two pipelines (does B really beat A?)
uv run docsplit compare a.yaml b.yaml --dataset my_dataset.json --metric exact
```

`examples/dataset.json` is synthetic and drives the simulated pipelines. `examples/packet/dataset.json` points at a
real generated PDF and drives the real ones. Run commands from the repo root: dataset paths inside the file may be
relative to it.

## The dataset

A JSON file with a list of **cases**. Each case is one packet, its checklist, and the expected answer:

```json
{"cases": [{
  "id": "case-1",
  "packet":    {"id": "case-1", "uri": "examples/packet/packet.pdf", "page_count": 6, "size_bytes": 610000},
  "checklist": {"items": [{"id": "FORM_A", "name": "Identification form"}]},
  "expected":  {"documents": [{"item_id": "FORM_A", "page_start": 2, "page_end": 3}]}
}]}
```

- `uri` is the path of a real PDF for real strategies. (Synthetic cases can carry text in `packet.meta.pages` and use
  the `inline` extractor.)
- `expected.documents` is the **ground truth**: a human's split, expressed with the same checklist ids.
- `ground_truth` (optional, default `"complete"`): set it to `"partial"` when humans labelled only *some* of the
  documents in the packet. It changes how extra documents are judged (see below).

## How a case is scored

For one case, `predicted` is what the pipeline returned and `expected` the ground truth. Documents are matched by
`item_id`:

| Metric | Definition |
|---|---|
| **precision** | matched ids / judged predicted ids. "Of what the model found, how much was expected?" What counts as *judged* depends on `ground_truth` (below). |
| **recall** | matched ids / expected ids. "Of what was expected, how much did the model find?" |
| **iou** | mean over matched ids of the page-range overlap (intersection over union of the two ranges). 1.0 means same pages. |
| **exact** | matched ids whose first and last page are both right / expected ids. The strictest measure. |
| **unlabelled** | predicted documents that sit on pages the ground truth does not label (a count, not a rate). |

### Complete and partial ground truth

A predicted document whose id is not in the expected answer is *extra*. Is it a mistake? It depends on whether the
humans labelled everything:

| `ground_truth` | An extra document on pages nobody labelled | An extra document overlapping a labelled one (different id) |
|---|---|---|
| `complete` (default) | a mistake: lowers precision | a mistake |
| `partial` | **not judged**: counted in `unlabelled`, precision ignores it | still a mistake |

So with partial truth, precision measures only what can be checked, and `unlabelled` tells you how much was left
unchecked: those documents may be correct finds or false alarms, and only a person can say. Review them (for
example with `scripts/diff_record.py`) before trusting a high precision. If a model finds nothing at all,
precision is 0; if everything it found is unlabelled, precision is 1 because nothing was shown to be wrong.

The report averages these over the cases that **succeeded**. A failed run (an exception in a stage) is counted in
`failed` and left out of the averages; it is never scored as zero. Tokens and cost are summed over all cases and
latency is the mean over all cases.

Columns of the table: `cases`, `failed`, `precision`, `recall`, `iou`, `exact`, `unlabelled` (summed),
`tokens_in`, `cost_usd` (0 unless the detector has `pricing`), `mean_latency_s`. Each row also shows the pipeline `digest`: two rows with the
same digest ran the same configuration.

### Limits of this scoring

- **One span per id.** If an item appears twice in the packet, or two items share the same pages, only one span per id
  is compared, and the result is a partial match. The prompts ask for each page to belong to exactly one document.
- **Mark partial ground truth as partial.** If humans labelled only some documents and the dataset says
  `complete`, a model that correctly finds more documents is punished in precision. Use `"ground_truth": "partial"`;
  recall and exact never depend on this.
- **The ground truth must use the same checklist and stage as the case.** If an item exists twice with different ids
  (the same form defined for two stages), a model that picks the other id is "wrong" for a reason the data created.
  Always check that every expected id is present in the case's checklist.
- **Few cases prove little.** Three packets can show a bug, not a winner.

## Re-scoring saved runs (free)

Calling a model costs money; scoring does not. After you fix a label, mark a case as partial, or change the scoring
rules, score the records you already saved instead of running the models again:

```bash
uv run python scripts/rescore.py my_dataset.json tmp
```

It takes the most recent record per pipeline and case and prints the same metrics. No model is called.

## Comparing two pipelines

`docsplit compare a.yaml b.yaml --dataset d.json` prints both rows and then:

| Line | Meaning |
|---|---|
| `paired_cases` | cases scored in **both** pipelines (the fair pool) |
| `only_a`, `only_b` | cases only one of them completed: coverage differences, not quality |
| `mean_diff` | mean of (B - A) for the chosen `--metric` (default `exact`) |
| `p_value` | two-sided sign-flip permutation test on the paired differences |

The p-value answers "if A and B were equally good, how often would a difference this large appear by chance?". It is
exact for up to 16 cases and sampled (5000 draws, fixed seed) beyond that. It needs enough cases that differ: with
all differences in the same direction you need **at least 6 differing cases** to reach p < 0.05. With fewer, the test
cannot conclude anything no matter how large the gap looks.

Always read `only_a` / `only_b` first: if one pipeline failed on cases the other completed, you are not comparing
the same thing.

## Building a dataset from your own PDFs

1. Pick 10 to 30 packets that look like production, including the hard ones (scans, long ones, tricky forms).
2. For each, write the checklist the packet should be split against (`[{"id": ..., "name": ...}]`).
3. Have a person mark the correct pages for each expected document. A spreadsheet is enough:
   `packet, item_id, page_start, page_end`.
4. Convert to the JSON above (a 15-line script) and point `uri` at the PDFs.
5. Check that every `item_id` of `expected` appears in the case's checklist, and that page ranges fit `page_count`.
6. Keep the dataset fixed. If you fix a label, that is a new version of the dataset: re-run every pipeline you compare.

Keep real documents out of version control (the repo's `tmp/` is ignored).

## Debugging a miss

Run with `--save-results`, then compare the saved record with the expectation:

```bash
uv run docsplit eval my.yaml --dataset my_dataset.json --save-results
uv run python scripts/diff_record.py tmp/result_<run_id>_<stamp>.json my_dataset.json
```

It prints one line per item: `OK`, `WRONG RANGE` (expected vs got), `MISSING`, `EXTRA`, plus the unmatched ranges
and any validator violations. Then read the record itself ([metrics-and-records.md](metrics-and-records.md)) to see
which stage was slow, how many tokens it used, whether OCR ran, and the model's own reasons for unmatched pages.

Typical causes, in order of how often they happen:

| Symptom | Likely cause |
|---|---|
| `MISSING` but the document is in the PDF | the item is not in the case's checklist, or its name is vague; the model put the pages in `unmatched` (read the reason) |
| `WRONG RANGE` by one page | continuation pages or a separator; window edges; ambiguous ground truth |
| `EXTRA` documents | the ground truth is partial, or the checklist has duplicate/near-duplicate items |
| low recall only on scans | the text layer is empty and OCR is off or poor: use `ocr_fallback`, check `ocr_pages` in the extract notes |
| run `failed` | read `error` in the record; commonly an expired cloud session or a model id that is not enabled |
| violations | the model left pages unaccounted for or overlapped two documents |

## Evaluating a change safely

1. Run the current pipeline on the dataset; keep its record as the baseline (`--save-results`).
2. Change one thing (a prompt version, a model, `chunk_size`, `scale`).
3. `docsplit compare baseline.yaml candidate.yaml`: check `only_a`/`only_b`, then `mean_diff` and `p_value`.
4. Look at cost and latency columns too: a small gain that doubles the cost may not be worth it.

Prompts are immutable and the digest changes with any parameter, so every row of every report can be traced to its
exact configuration.
