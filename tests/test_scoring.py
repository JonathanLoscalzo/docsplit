from __future__ import annotations

import pytest

from docsplit.core.types import DocSpan, SplitResult
from docsplit.harness.dataset import GoldenCase
from docsplit.harness.scoring import score


def split(*docs: tuple[str, int, int]) -> SplitResult:
    return SplitResult(documents=[DocSpan(item_id=i, page_start=s, page_end=e) for i, s, e in docs])


EXPECTED = split(("A", 1, 2), ("B", 3, 4))


def test_complete_truth_counts_every_extra_document_as_a_mistake() -> None:
    predicted = split(("A", 1, 2), ("B", 3, 4), ("X", 10, 12))  # X is on pages nobody labelled
    result = score(predicted=predicted, expected=EXPECTED, complete=True)
    assert result.precision == pytest.approx(2 / 3) and result.recall == 1.0 and result.exact == 1.0
    assert result.unlabelled == 1


def test_partial_truth_does_not_judge_documents_on_unlabelled_pages() -> None:
    predicted = split(("A", 1, 2), ("B", 3, 4), ("X", 10, 12))
    result = score(predicted=predicted, expected=EXPECTED, complete=False)
    assert result.precision == 1.0 and result.unlabelled == 1


def test_partial_truth_still_punishes_a_conflict_with_a_labelled_document() -> None:
    # Y overlaps the labelled pages of B under another item id: that is a real error in both modes
    predicted = split(("A", 1, 2), ("Y", 3, 4))
    result = score(predicted=predicted, expected=EXPECTED, complete=False)
    assert result.unlabelled == 0 and result.precision == 0.5 and result.recall == 0.5


def test_precision_edge_cases_with_nothing_judged() -> None:
    only_unlabelled = score(predicted=split(("X", 10, 12)), expected=EXPECTED, complete=False)
    assert only_unlabelled.precision == 1.0 and only_unlabelled.recall == 0.0
    nothing_found = score(predicted=split(), expected=EXPECTED, complete=False)
    assert nothing_found.precision == 0.0 and nothing_found.unlabelled == 0


def test_wrong_range_is_matched_but_not_exact() -> None:
    result = score(predicted=split(("A", 1, 3), ("B", 3, 4)), expected=EXPECTED)
    assert result.precision == 1.0 and result.exact == 0.5 and 0.5 < result.iou < 1.0


def test_dataset_ground_truth_defaults_to_complete_and_accepts_partial() -> None:
    base = {
        "id": "c",
        "packet": {"id": "c", "uri": "x.pdf", "page_count": 4},
        "checklist": {"items": [{"id": "A", "name": "A"}]},
        "expected": {"documents": [{"item_id": "A", "page_start": 1, "page_end": 2}]},
    }
    assert GoldenCase.model_validate(base).ground_truth == "complete"
    assert GoldenCase.model_validate({**base, "ground_truth": "partial"}).ground_truth == "partial"
    with pytest.raises(ValueError, match="ground_truth"):
        GoldenCase.model_validate({**base, "ground_truth": "maybe"})


def test_rescore_script_uses_the_latest_record_per_pipeline_and_case(tmp_path) -> None:
    import importlib.util
    import json
    import os
    from pathlib import Path

    script = Path(__file__).resolve().parent.parent / "scripts" / "rescore.py"
    spec = importlib.util.spec_from_file_location("rescore", script)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    dataset = tmp_path / "d.json"
    dataset.write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "id": "c",
                        "packet": {"id": "c", "uri": "x.pdf", "page_count": 12},
                        "checklist": {"items": [{"id": "A", "name": "A"}, {"id": "X", "name": "X"}]},
                        "expected": {"documents": [{"item_id": "A", "page_start": 1, "page_end": 2}]},
                        "ground_truth": "partial",
                    }
                ]
            }
        )
    )

    def record(name: str, documents: list[dict], mtime: int) -> None:
        path = tmp_path / name
        path.write_text(
            json.dumps(
                {
                    "input": {"packet": {"id": "c"}},
                    "metadata": {"pipeline": "p", "status": "ok"},
                    "output": {"documents": documents, "unmatched": [], "violations": []},
                }
            )
        )
        os.utime(path, (mtime, mtime))

    record("result_old.json", [], 1_000)  # an older run that found nothing: must be ignored
    record(
        "result_new.json",
        [
            {"item_id": "A", "page_start": 1, "page_end": 2},
            {"item_id": "X", "page_start": 8, "page_end": 9},
        ],
        2_000,
    )
    scores = module.rescore(dataset, tmp_path)
    assert list(scores) == ["p"] and len(scores["p"]) == 1
    assert scores["p"][0].precision == 1.0 and scores["p"][0].unlabelled == 1
