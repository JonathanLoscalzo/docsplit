from __future__ import annotations

import json
from pathlib import Path

import pypdfium2
import pytest

from docsplit.clients.cli import main
from docsplit.harness.dataset import load_checklist

PIPELINE = """
name: plain
stages:
  - extract: {use: pdfium}
  - detect: {use: ocr_llm, llm: {use: fake_text}}
  - validate: {use: coverage}
"""


def test_load_checklist_accepts_a_plain_list_and_the_wrapped_form(tmp_path: Path) -> None:
    plain = tmp_path / "a.json"
    plain.write_text(json.dumps([{"id": 7, "name": "Form"}]))
    wrapped = tmp_path / "b.json"
    wrapped.write_text(json.dumps({"items": [{"id": "7", "name": "Form"}]}))
    assert load_checklist(plain).items == load_checklist(wrapped).items
    assert load_checklist(plain).items[0].id == "7"  # ids are always strings


def test_split_one_real_pdf_from_the_command_line(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    doc = pypdfium2.PdfDocument.new()
    for _ in range(3):
        doc.new_page(200, 200)
    pdf = tmp_path / "packet.pdf"
    doc.save(str(pdf))
    doc.close()
    checklist = tmp_path / "checklist.json"
    checklist.write_text(json.dumps([{"id": "A", "name": "Form A"}]))
    pipeline = tmp_path / "plain.yaml"
    pipeline.write_text(PIPELINE)
    out = tmp_path / "records"

    code = main(
        ["split", str(pdf), "--checklist", str(checklist), "--pipeline", str(pipeline), "--results-dir", str(out)]
    )
    shown = capsys.readouterr().out
    assert code == 0  # blank pages carry no titles: everything is unmatched but accounted for
    assert "plain: ok" in shown and "(unmatched)" in shown and "stages:" in shown
    assert len(list(out.glob("result_*.json"))) == 1  # saved by default

    assert (
        main(["split", str(pdf), "--checklist", str(checklist), "--pipeline", str(pipeline), "--no-save", "--json"])
        == 0
    )
    assert '"run_id"' in capsys.readouterr().out


def test_a_missing_file_gives_a_clear_error_not_a_traceback(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(["split", "nope.pdf", "--checklist", "nope.json", "--pipeline", "nope.yaml"])
    err = capsys.readouterr().err
    assert code == 2 and "PDF file not found: nope.pdf" in err and "Traceback" not in err


def test_the_bundled_example_packet_is_consistent() -> None:
    from docsplit.core import pdfium
    from docsplit.harness.dataset import load_dataset

    root = Path(__file__).resolve().parent.parent / "examples" / "packet"
    case = load_dataset(root / "dataset.json")[0]
    assert pdfium.page_count(root / "packet.pdf") == case.packet.page_count == 6
    assert [i.id for i in load_checklist(root / "checklist.json").items] == [i.id for i in case.checklist.items]
    assert [(d.item_id, d.page_start, d.page_end) for d in case.expected.documents] == [
        ("FORM_A", 2, 3),
        ("FORM_B", 4, 5),
        ("ANNEX_1", 6, 6),
    ]


def test_split_summary_shows_what_each_stage_did(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    doc = pypdfium2.PdfDocument.new()
    for _ in range(3):
        doc.new_page(200, 200)
    pdf = tmp_path / "packet.pdf"
    doc.save(str(pdf))
    doc.close()
    checklist = tmp_path / "c.json"
    checklist.write_text(json.dumps([{"id": "A", "name": "Form A"}]))
    pipeline = tmp_path / "p.yaml"
    pipeline.write_text(
        "name: p\nstages:\n"
        "  - optimize: {use: chain, stages: [{use: qpdf}]}\n"
        "  - extract: {use: pdfium}\n"
        "  - detect: {use: ocr_llm, llm: {use: fake_text}}\n"
        "  - validate: {use: coverage}\n"
    )
    assert main(["split", str(pdf), "--checklist", str(checklist), "--pipeline", str(pipeline), "--no-save"]) == 0
    shown = capsys.readouterr().out
    assert "stages:" in shown and "optimize" in shown
    assert ("MB ->" in shown) or ("kept the original file" in shown)  # bytes, or why nothing changed
    assert "3 pages read, 0 through OCR" in shown  # counted once, not twice
