"""Score saved run records again against a dataset: no model is called, so it costs nothing.

    uv run python scripts/rescore.py tmp/samples/dataset.json tmp

Use it after fixing a label, marking a case's ground truth as partial, or changing the scoring rules. For each
(pipeline, case) only the most recent record in the folder is used.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

from docsplit.core.types import SplitResult
from docsplit.harness.dataset import load_dataset
from docsplit.harness.scoring import CaseScore, score


def rescore(dataset: Path, records_dir: Path) -> dict[str, list[CaseScore]]:
    cases = {case.packet.id: case for case in load_dataset(dataset)}
    latest: dict[tuple[str, str], tuple[float, dict]] = {}
    for path in records_dir.glob("result_*.json"):
        record = json.loads(path.read_text(encoding="utf-8"))
        packet_id = record["input"]["packet"]["id"]
        if packet_id not in cases or record["output"] is None or record["metadata"]["status"] != "ok":
            continue
        key = (record["metadata"]["pipeline"], packet_id)
        if key not in latest or path.stat().st_mtime > latest[key][0]:
            latest[key] = (path.stat().st_mtime, record)
    scores: dict[str, list[CaseScore]] = defaultdict(list)
    for (pipeline, packet_id), (_, record) in sorted(latest.items()):
        case = cases[packet_id]
        scores[pipeline].append(
            score(
                predicted=SplitResult.model_validate(record["output"]),
                expected=case.expected,
                complete=case.ground_truth == "complete",
            )
        )
    return scores


def _mean(cases: list[CaseScore], field: str) -> float:
    return sum(getattr(c, field) for c in cases) / len(cases)


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    scores = rescore(Path(sys.argv[1]), Path(sys.argv[2]))
    if not scores:
        print("no matching records found")
        return 1
    print("| pipeline | cases | precision | recall | iou | exact | unlabelled |")
    print("|---|---|---|---|---|---|---|")
    for pipeline, cases in scores.items():
        print(
            f"| {pipeline} | {len(cases)} | {_mean(cases, 'precision'):.3f} | {_mean(cases, 'recall'):.3f} | "
            f"{_mean(cases, 'iou'):.3f} | {_mean(cases, 'exact'):.3f} | {sum(c.unlabelled for c in cases)} |"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
