"""Run a pipeline over a dataset, aggregate quality + cost + latency, compare two pipelines."""

from __future__ import annotations

import itertools
import random
from statistics import mean

from pydantic import BaseModel

from docsplit.harness.dataset import GoldenCase
from docsplit.harness.scoring import CaseScore, score
from docsplit.pipeline.pipeline import Pipeline
from docsplit.pipeline.run_models import RunResult
from docsplit.pipeline.runner import InProcessRunner, Runner


class CaseEval(BaseModel):
    case_id: str
    run: RunResult
    score: CaseScore | None  # None when the run failed: excluded from averages, never zero-filled


class EvalReport(BaseModel):
    pipeline: str
    spec_digest: str
    cases: list[CaseEval]

    @property
    def scored(self) -> list[CaseEval]:
        return [c for c in self.cases if c.score is not None]

    def summary(self) -> dict[str, float]:
        ok = [c for c in self.scored if c.score is not None]
        n = len(ok) or 1
        return {
            "cases": len(self.cases),
            "failed": len(self.cases) - len(ok),
            "precision": sum(c.score.precision for c in ok if c.score) / n,
            "recall": sum(c.score.recall for c in ok if c.score) / n,
            "iou": sum(c.score.iou for c in ok if c.score) / n,
            "exact": sum(c.score.exact for c in ok if c.score) / n,
            "unlabelled": sum(c.score.unlabelled for c in ok if c.score),
            "tokens_in": sum(c.run.total.tokens_in for c in self.cases),
            "tokens_out": sum(c.run.total.tokens_out for c in self.cases),
            "cost_usd": sum(c.run.total.cost_usd for c in self.cases),
            "mean_latency_s": (mean(c.run.total.duration_s for c in self.cases) if self.cases else 0.0),
        }


async def evaluate(pipeline: Pipeline, cases: list[GoldenCase], *, runner: Runner | None = None) -> EvalReport:
    runs = await (runner or InProcessRunner()).run_many(pipeline, [(c.packet, c.checklist) for c in cases])
    evals = [
        CaseEval(
            case_id=c.id,
            run=r,
            score=(
                score(predicted=r.result, expected=c.expected, complete=c.ground_truth == "complete")
                if r.status == "ok" and r.result
                else None
            ),
        )
        for c, r in zip(cases, runs, strict=True)
    ]
    return EvalReport(pipeline=pipeline.name, spec_digest=pipeline.spec.digest(), cases=evals)


def paired_p_value(diffs: list[float], *, seed: int = 0, samples: int = 5000) -> float:
    """Two-sided sign-flip permutation test on paired differences (exact when n <= 16)."""
    if not diffs or all(d == 0 for d in diffs):
        return 1.0
    observed = abs(sum(diffs))
    if len(diffs) <= 16:
        signs = itertools.product((1, -1), repeat=len(diffs))
        totals = [abs(sum(s * d for s, d in zip(sg, diffs, strict=True))) for sg in signs]
    else:
        rng = random.Random(seed)  # noqa: S311  # nosec B311 - statistics, not security
        totals = [abs(sum(rng.choice((1, -1)) * d for d in diffs)) for _ in range(samples)]
    return sum(t >= observed - 1e-12 for t in totals) / len(totals)


def compare(a: EvalReport, b: EvalReport, *, metric: str = "exact") -> dict[str, float]:
    """Paired comparison over cases that scored in both reports (the apples-to-apples pool)."""
    by_id = {c.case_id: c for c in b.scored}
    pairs = [
        (getattr(c.score, metric), getattr(by_id[c.case_id].score, metric)) for c in a.scored if c.case_id in by_id
    ]
    diffs = [y - x for x, y in pairs]
    return {
        "paired_cases": len(pairs),
        "only_a": len(a.scored) - len(pairs),
        "only_b": len(b.scored) - len(pairs),
        "mean_diff": mean(diffs) if diffs else 0.0,
        "p_value": paired_p_value(diffs),
    }


def render_markdown(reports: list[EvalReport]) -> str:
    cols = [
        "cases",
        "failed",
        "precision",
        "recall",
        "iou",
        "exact",
        "unlabelled",
        "tokens_in",
        "cost_usd",
        "mean_latency_s",
    ]
    lines = [
        "| pipeline | digest | " + " | ".join(cols) + " |",
        "|" + "---|" * (len(cols) + 2),
    ]
    for r in reports:
        s = r.summary()
        cells = [
            ((f"{s[c]:.6f}" if c == "cost_usd" else f"{s[c]:.3f}") if isinstance(s[c], float) else str(s[c]))
            for c in cols
        ]
        lines.append(f"| {r.pipeline} | {r.spec_digest} | " + " | ".join(cells) + " |")
    return "\n".join(lines)
