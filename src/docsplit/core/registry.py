"""Plugin registry. Third-party packages register through entry points, no core changes."""

from __future__ import annotations

from collections.abc import Callable
from importlib.metadata import entry_points
from typing import Any

KINDS = ("optimizer", "extractor", "detector", "validator", "llm", "ocr_engine")


class UnknownComponent(KeyError):
    pass


class Registry:
    """Maps ``(kind, name)`` to a factory. Entry point groups are ``docsplit.<kind>s``."""

    def __init__(self) -> None:
        self._factories: dict[tuple[str, str], Callable[..., Any]] = {}

    def register(self, kind: str, name: str, factory: Callable[..., Any]) -> None:
        if kind not in KINDS:
            raise ValueError(f"unknown kind {kind!r}; expected one of {KINDS}")
        if (kind, name) in self._factories:
            raise ValueError(f"{kind} {name!r} is already registered")
        self._factories[(kind, name)] = factory

    def create(self, kind: str, name: str, **params: Any) -> Any:
        try:
            factory = self._factories[(kind, name)]
        except KeyError:
            available = sorted(self.names(kind))
            raise UnknownComponent(f"no {kind} named {name!r}; available: {available}") from None
        return factory(**params)

    def names(self, kind: str) -> list[str]:
        return sorted(n for (k, n) in self._factories if k == kind)

    def load_entry_points(self) -> None:
        for kind in KINDS:
            for ep in entry_points(group=f"docsplit.{kind}s"):
                if (kind, ep.name) not in self._factories:
                    self.register(kind, ep.name, ep.load())
