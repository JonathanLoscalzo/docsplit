"""Per-case metrics. Documents are matched by item id (one span per id: a known limit).

Ground truth can be **complete** (every document in the packet is labelled) or **partial** (humans labelled only
some). With a partial truth a predicted document that sits on pages nobody labelled is neither right nor wrong: it
is counted as ``unlabelled`` and left out of precision. A predicted document that overlaps a labelled one under a
different item id is still an error in both modes.
"""

from __future__ import annotations

from pydantic import BaseModel

from docsplit.core.types import DocSpan, SplitResult


class CaseScore(BaseModel):
    precision: float
    recall: float
    iou: float  # mean page-range IoU over matched items
    exact: float  # share of expected items with exactly the right range
    unlabelled: int = 0  # predicted documents on pages the ground truth does not label


def _iou(a: DocSpan, b: DocSpan) -> float:
    inter = max(0, min(a.page_end, b.page_end) - max(a.page_start, b.page_start) + 1)
    union = (a.page_end - a.page_start + 1) + (b.page_end - b.page_start + 1) - inter
    return inter / union if union else 0.0


def _pages(doc: DocSpan) -> set[int]:
    return set(range(doc.page_start, doc.page_end + 1))


def _precision(*, matched: int, judged: int, found_anything: bool) -> float:
    """matched / judged. With nothing judged: 0.0 if the model found nothing at all, 1.0 if everything it
    found fell on unlabelled pages (nothing was shown to be wrong)."""
    if judged:
        return matched / judged
    return 1.0 if found_anything else 0.0


def score(*, predicted: SplitResult, expected: SplitResult, complete: bool = True) -> CaseScore:
    pred = {d.item_id: d for d in predicted.documents}
    exp = {d.item_id: d for d in expected.documents}
    matched = pred.keys() & exp.keys()
    ious = [_iou(pred[i], exp[i]) for i in matched]
    exact = sum((pred[i].page_start, pred[i].page_end) == (exp[i].page_start, exp[i].page_end) for i in matched)

    labelled_pages: set[int] = set().union(*(_pages(d) for d in exp.values())) if exp else set()
    unlabelled = sum(1 for i, d in pred.items() if i not in exp and not (_pages(d) & labelled_pages))
    # Complete truth: every extra document is a mistake. Partial truth: unlabelled ones are not judged.
    judged = len(pred) if complete else len(pred) - unlabelled
    precision = _precision(matched=len(matched), judged=judged, found_anything=bool(pred))
    return CaseScore(
        precision=precision,
        recall=len(matched) / len(exp) if exp else 1.0,
        iou=sum(ious) / len(ious) if ious else 0.0,
        exact=exact / len(exp) if exp else 1.0,
        unlabelled=unlabelled,
    )
