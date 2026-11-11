"""Per-run provider credentials (bring-your-own key), carried in a ContextVar.

Pipelines are built once from YAML; credentials differ per run, so adapters read them at call time.
asyncio tasks copy the context, so concurrent runs never see each other's secrets.
"""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar

_CURRENT: ContextVar[dict[str, str] | None] = ContextVar("docsplit_credentials", default=None)


def current_credentials() -> dict[str, str]:
    return _CURRENT.get() or {}


@contextmanager
def use_credentials(creds: dict[str, str] | None) -> Generator[None]:
    token = _CURRENT.set(creds)
    try:
        yield
    finally:
        _CURRENT.reset(token)
