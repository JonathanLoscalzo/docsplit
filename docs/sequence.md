# Sequence of `docsplit eval`

```mermaid
sequenceDiagram
    autonumber
    participant CLI
    participant H as Harness
    participant R as Runner
    participant P as Pipeline
    participant S as Stages
    participant X as LLM / OCR

    Note over CLI: load dataset.json and pipeline YAML
    CLI->>H: evaluate(pipeline, cases)
    H->>R: run_many(jobs)
    loop each case, concurrently (bounded)
        R->>P: run(packet, checklist)
        Note over P: per stage: when? then span then run
        opt optimize (only if `when` holds)
            P->>S: optimize.run(state)
            S-->>P: StageResult (smaller packet)
        end
        P->>S: extract.run(state)
        S->>X: ocr.read(page) for weak pages only
        X-->>S: OCR text
        S-->>P: StageResult (page_texts)
        P->>S: detect.run(state)
        par each chunk
            S->>X: complete(request)
            X-->>S: JSON + tokens
        end
        S-->>P: StageResult (result, merged edges)
        P->>S: validate.run(state)
        S-->>P: StageResult (violations)
        P-->>R: RunResult (result, stages, metrics, spans)
    end
    Note over P: after the last stage: totals, optional record file, temp files deleted
    R-->>H: list of RunResult
    Note over H: score(predicted, expected)
    H-->>CLI: EvalReport
    Note over CLI: print table
```
