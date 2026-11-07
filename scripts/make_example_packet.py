"""Generate a small synthetic scanned packet (images only, no text layer) to try the CLI.

    uv run python scripts/make_example_packet.py

Writes examples/packet/{packet.pdf, checklist.json, dataset.json}. Needs Pillow.
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "examples" / "packet"
WIDTH, HEIGHT = 1275, 1650  # US Letter at 150 dpi
CHECKLIST = [
    {"id": "FORM_A", "name": "Identification form"},
    {"id": "FORM_B", "name": "Compliance statement"},
    {"id": "ANNEX_1", "name": "Technical annex"},
]
# (title printed on the page, checklist item or None)
PAGES = [
    ("COVER SHEET", None),
    ("IDENTIFICATION FORM", "FORM_A"),
    ("IDENTIFICATION FORM (continued)", "FORM_A"),
    ("COMPLIANCE STATEMENT", "FORM_B"),
    ("COMPLIANCE STATEMENT (continued)", "FORM_B"),
    ("TECHNICAL ANNEX", "ANNEX_1"),
]


def render(title: str, number: int, total: int) -> Image.Image:
    page = Image.new("RGB", (WIDTH, HEIGHT), "white")
    draw = ImageDraw.Draw(page)
    draw.text((100, 140), title, fill="black", font=ImageFont.load_default(size=70))
    body = ImageFont.load_default(size=40)
    for line in range(8):
        draw.text((100, 320 + line * 90), f"Sample text line {line + 1} for this page.", fill="black", font=body)
    draw.text((100, HEIGHT - 160), f"Page {number} of {total}", fill="black", font=body)
    return page


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    images = [render(title, n, len(PAGES)) for n, (title, _) in enumerate(PAGES, start=1)]
    pdf = OUT / "packet.pdf"
    images[0].save(pdf, format="PDF", save_all=True, append_images=images[1:], resolution=150)

    (OUT / "checklist.json").write_text(json.dumps(CHECKLIST, indent=2) + "\n", encoding="utf-8")

    documents: list[dict] = []
    for number, (_, item) in enumerate(PAGES, start=1):
        if item is None:
            continue
        if documents and documents[-1]["item_id"] == item and documents[-1]["page_end"] == number - 1:
            documents[-1]["page_end"] = number
        else:
            documents.append({"item_id": item, "page_start": number, "page_end": number})
    case = {
        "id": "example",
        "packet": {
            "id": "example",
            "uri": "examples/packet/packet.pdf",  # relative: run from the repo root
            "page_count": len(PAGES),
            "size_bytes": pdf.stat().st_size,
        },
        "checklist": {"items": CHECKLIST},
        "expected": {"documents": documents},
    }
    (OUT / "dataset.json").write_text(json.dumps({"cases": [case]}, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {pdf} ({pdf.stat().st_size // 1024} KB, {len(PAGES)} pages) + checklist.json + dataset.json")


if __name__ == "__main__":
    main()
