from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "diff_record.py"


def load_diff():
    spec = importlib.util.spec_from_file_location("diff_record", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.diff


def test_diff_reports_ok_wrong_missing_and_extra() -> None:
    case = {
        "checklist": {
            "items": [{"id": "A", "name": "Form A"}, {"id": "B", "name": "Form B"}, {"id": "C", "name": "C"}]
        },
        "expected": {
            "documents": [
                {"item_id": "A", "page_start": 1, "page_end": 2},
                {"item_id": "B", "page_start": 3, "page_end": 4},
                {"item_id": "C", "page_start": 5, "page_end": 5},
            ]
        },
    }
    record = {
        "output": {
            "documents": [
                {"item_id": "A", "page_start": 1, "page_end": 2},
                {"item_id": "B", "page_start": 3, "page_end": 3},
                {"item_id": "Z", "page_start": 6, "page_end": 6},
            ],
            "unmatched": [{"page_start": 4, "page_end": 4, "reason": "cover"}],
            "violations": [],
        }
    }
    lines = load_diff()(record, case)
    assert lines[0].startswith("OK") and "A (Form A)" in lines[0]
    assert lines[1].startswith("WRONG RANGE") and "expected 3-4, got 3-3" in lines[1]
    assert lines[2].startswith("MISSING") and "C" in lines[2]
    assert any(line.startswith("EXTRA") and "Z" in line for line in lines)
    assert any(line.startswith("UNMATCHED") for line in lines)
