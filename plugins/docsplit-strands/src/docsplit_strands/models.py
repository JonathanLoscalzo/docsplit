"""Build a Strands model from plain config (YAML) or pass a ready model through."""

from __future__ import annotations

import importlib
from collections.abc import Mapping
from typing import Any

_PROVIDERS: dict[str, tuple[str, str]] = {
    "bedrock": ("strands.models.bedrock", "BedrockModel"),
    "anthropic": ("strands.models.anthropic", "AnthropicModel"),
    "gemini": ("strands.models.gemini", "GeminiModel"),
    "openai": ("strands.models.openai", "OpenAIModel"),
    "litellm": ("strands.models.litellm", "LiteLLMModel"),
    "ollama": ("strands.models.ollama", "OllamaModel"),
}


def build_model(spec: Any) -> Any:
    """``{provider: bedrock, model_id: ...}`` -> Strands model; anything else is returned as is.

    Extra keys are passed to the provider's constructor. Credentials are never read from the
    config: boto3 / the provider SDK resolve them (``AWS_PROFILE``, API key env vars...).
    """
    if not isinstance(spec, Mapping):
        return spec
    config = dict(spec)
    provider = config.pop("provider", "bedrock")
    if provider not in _PROVIDERS:
        raise ValueError(f"unknown provider {provider!r}; available: {sorted(_PROVIDERS)}")
    module_name, class_name = _PROVIDERS[provider]
    try:
        module = importlib.import_module(module_name)
    except ImportError as exc:
        raise ImportError(f"provider {provider!r} needs its extra: pip install 'strands-agents[{provider}]'") from exc
    return getattr(module, class_name)(**config)


def model_name(model: Any) -> str:
    """Best-effort model id for metrics."""
    try:
        config = model.get_config()
        found = config.get("model_id") if isinstance(config, Mapping) else None
        return str(found or type(model).__name__)
    except Exception:
        return type(model).__name__
