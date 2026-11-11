"""Text LLM through LiteLLM. Credentials come from the run (``use_credentials``), then from env vars.

YAML: ``llm: {use: litellm, model: openrouter/anthropic/claude-sonnet-4}``. The model may also come from
the credential (key ``model``), so each user can pick their own provider.
"""

from __future__ import annotations

import json
from typing import Any

import litellm

from docsplit.core.credentials import current_credentials
from docsplit.core.llm import LLMRequest, LLMResponse

# credential keys that may be forwarded to litellm; anything else is ignored
_FORWARD = ("api_key", "api_base", "aws_access_key_id", "aws_secret_access_key", "aws_region_name")


class LiteLLM:
    def __init__(self, model: str | None = None, temperature: float = 0.0, max_tokens: int = 8192) -> None:
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens

    async def complete(self, request: LLMRequest) -> LLMResponse:
        creds = current_credentials()
        model = creds.get("model") or self.model
        if not model:
            raise ValueError("no model: set `model` in the pipeline or in the credential")
        kwargs: dict[str, Any] = {k: creds[k] for k in _FORWARD if creds.get(k)}
        resp: Any = await litellm.acompletion(  # non-streaming: ModelResponse (typed loosely upstream)
            model=model,
            messages=[{"role": "system", "content": request.system}, {"role": "user", "content": request.user}],
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            response_format={"type": "json_object"},
            **kwargs,
        )
        text = resp.choices[0].message.content or "{}"
        usage = resp.usage
        try:
            cost = float(litellm.completion_cost(completion_response=resp))
        except Exception:  # unknown model price: report 0, don't fail the run
            cost = 0.0
        return LLMResponse(
            data=json.loads(_strip_fence(text)),
            tokens_in=usage.prompt_tokens,
            tokens_out=usage.completion_tokens,
            cost_usd=cost,
            model=model,
        )


def _strip_fence(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1].rsplit("```", 1)[0]
    return t
