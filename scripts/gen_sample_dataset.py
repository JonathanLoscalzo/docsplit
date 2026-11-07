"""Generate the tiny synthetic dataset used by the examples and tests (no real PDFs)."""

from __future__ import annotations

import json
from itertools import groupby
from pathlib import Path

CHECKLIST = {
    "version": "demo-1",
    "items": [
        {"id": "FORM_A", "name": "Identification form"},
        {"id": "FORM_B", "name": "Compliance statement"},
        {"id": "ANNEX_1", "name": "Technical annex", "max_pages": 6},
    ],
}
KNOWN = {item["id"] for item in CHECKLIST["items"]}


def page(number: int, label: str, *, weak: bool = False) -> dict:
    return {
        "number": number,
        "image_label": label,
        "text": "TITLE: ???\n@@ ## ~~" if weak else f"TITLE: {label}\nbody of page {number}",
        "text_quality": 0.3 if weak else 0.95,
        "ocr_text": f"TITLE: {label}\nbody of page {number}",
    }


def case(case_id: str, size_mb: int, labels: list[str], weak: frozenset[int] = frozenset()) -> dict:
    pages = [page(i, lab, weak=i in weak) for i, lab in enumerate(labels, start=1)]
    docs: list[dict] = []
    unmatched: list[dict] = []
    for label, group in groupby(enumerate(labels, start=1), key=lambda p: p[1]):
        numbers = [n for n, _ in group]
        if label in KNOWN:
            docs.append({"item_id": label, "page_start": numbers[0], "page_end": numbers[-1]})
        else:
            unmatched.append({"page_start": numbers[0], "page_end": numbers[-1], "reason": "not in checklist"})
    return {
        "id": case_id,
        "packet": {
            "id": case_id,
            "uri": f"mem://{case_id}",
            "page_count": len(labels),
            "size_bytes": size_mb * 1024 * 1024,
            "meta": {"pages": pages},
        },
        "checklist": CHECKLIST,
        "expected": {"documents": docs, "unmatched": unmatched},
    }


def main() -> None:
    cases = [
        case("clean-8", 5, ["COVER"] + ["FORM_A"] * 3 + ["FORM_B"] * 2 + ["ANNEX_1"] * 2),
        case(
            "scan-10",
            30,
            ["FORM_A"] * 3 + ["FORM_B"] * 2 + ["SEPARATOR"] + ["ANNEX_1"] * 4,
            weak=frozenset({2, 9}),
        ),
        case("long-14", 12, ["COVER"] + ["FORM_A"] * 6 + ["FORM_B"] * 2 + ["ANNEX_1"] * 5),
    ]
    out = Path(__file__).resolve().parent.parent / "examples" / "dataset.json"
    out.write_text(json.dumps({"cases": cases}, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out} ({len(cases)} cases)")


if __name__ == "__main__":
    main()
