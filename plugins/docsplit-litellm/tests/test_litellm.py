from types import SimpleNamespace

import docsplit_litellm
import pytest

from docsplit.core.credentials import use_credentials
from docsplit.core.llm import LLMRequest


def fake_response() -> SimpleNamespace:
    msg = SimpleNamespace(content='```json\n{"documents": [], "unmatched": []}\n```')
    return SimpleNamespace(
        choices=[SimpleNamespace(message=msg)], usage=SimpleNamespace(prompt_tokens=10, completion_tokens=3)
    )


async def test_uses_run_credentials_and_parses_fenced_json(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict = {}

    async def acompletion(**kw):
        seen.update(kw)
        return fake_response()

    monkeypatch.setattr(docsplit_litellm.litellm, "acompletion", acompletion)
    llm = docsplit_litellm.LiteLLM()
    with use_credentials({"model": "openrouter/x", "api_key": "sk-1", "evil": "ignored"}):
        out = await llm.complete(LLMRequest(system="s", user="u"))
    assert seen["model"] == "openrouter/x" and seen["api_key"] == "sk-1" and "evil" not in seen
    assert out.data == {"documents": [], "unmatched": []} and out.tokens_in == 10 and out.tokens_out == 3


async def test_needs_a_model() -> None:
    with pytest.raises(ValueError, match="no model"):
        await docsplit_litellm.LiteLLM().complete(LLMRequest(system="s", user="u"))
