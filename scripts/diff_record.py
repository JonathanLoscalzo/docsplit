"""Compare a saved run record with the expected answer of a dataset case.

    uv run python scripts/diff_record.py tmp/result_<run_id>_<stamp>.json examples/packet/dataset.json

Prints, per checklist item: exact matches, wrong page ranges, missing documents and extra ones.
Uses only the standard library.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def diff(record: dict[str, Any], case: dict[str, Any]) -> list[str]:
    names = {item["id"]: item["name"] for item in case["checklist"]["items"]}
    expected = {d["item_id"]: d for d in case["expected"]["documents"]}
    predicted = {d["item_id"]: d for d in (record["output"] or {}).get("documents", [])}

    def label(item_id: str) -> str:
        return f"{item_id} ({names.get(item_id, '?')})"

    def span(doc: dict[str, Any]) -> str:
        return f"{doc['page_start']}-{doc['page_end']}"

    lines: list[str] = []
    for item_id, exp in expected.items():
        got = predicted.get(item_id)
        if got is None:
            lines.append(f"MISSING     {label(item_id)}: expected pages {span(exp)}, not found")
        elif span(got) == span(exp):
            lines.append(f"OK          {label(item_id)}: pages {span(exp)}")
        else:
            lines.append(f"WRONG RANGE {label(item_id)}: expected {span(exp)}, got {span(got)}")
    for item_id, got in predicted.items():
        if item_id not in expected:
            lines.append(f"EXTRA       {label(item_id)}: pages {span(got)} (not in the expected answer)")
    for gap in (record["output"] or {}).get("unmatched", []):
        lines.append(f"UNMATCHED   pages {gap['page_start']}-{gap['page_end']}: {gap['reason'][:80]}")
    for violation in (record["output"] or {}).get("violations", []):
        lines.append(f"VIOLATION   {violation}")
    return lines


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    record = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    cases = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))["cases"]
    packet_id = record["input"]["packet"]["id"]
    case = next((c for c in cases if c["packet"]["id"] == packet_id), None)
    if case is None:
        print(f"no case for packet id {packet_id!r} in {sys.argv[2]}", file=sys.stderr)
        return 1
    meta = record["metadata"]
    print(f"{meta['pipeline']} on {packet_id}: status={meta['status']}")
    print("\n".join(diff(record, case)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
