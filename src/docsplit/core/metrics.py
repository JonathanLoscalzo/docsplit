"""Per-stage metadata. The same shape for every stage so any pipeline can be compared."""

from __future__ import annotations

from pydantic import BaseModel, Field


class Metrics(BaseModel):
    duration_s: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    tokens_thinking: int = 0
    pages: int = 0
    bytes_in: int = 0
    bytes_out: int = 0
    cost_usd: float = 0.0
    llm_calls: int = 0
    retries: int = 0
    models: list[str] = Field(default_factory=list)

    def __add__(self, other: Metrics) -> Metrics:
        """Combine two metrics into a new one (used to total the stages of a run or the windows of a chunked detector).

        Every numeric field is summed. `models` is merged without duplicates, keeping first-seen order.
        Neither operand is modified.
        """
        data = {
            name: getattr(self, name) + getattr(other, name) for name in type(self).model_fields if name != "models"
        }
        models = list(dict.fromkeys([*self.models, *other.models]))
        return Metrics(**data, models=models)
