from __future__ import annotations

import pytest

from docsplit.pipeline.spec import SpecError, expand_env


def test_expand_env_uses_value_default_or_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DS_A", "alpha")
    monkeypatch.delenv("DS_B", raising=False)
    data = {"x": "${DS_A}", "y": ["${DS_B:-fallback}", {"z": "pre-${DS_A}-post"}], "n": 3}
    assert expand_env(data) == {"x": "alpha", "y": ["fallback", {"z": "pre-alpha-post"}], "n": 3}
    with pytest.raises(SpecError, match="DS_B"):
        expand_env("${DS_B}")
