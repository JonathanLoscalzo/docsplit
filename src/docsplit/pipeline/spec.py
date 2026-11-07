"""Pipeline specification: plain data (YAML) that names stages and their parameters."""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

STEP_KINDS = {
    "optimize": "optimizer",
    "extract": "extractor",
    "detect": "detector",
    "validate": "validator",
}


class SpecError(ValueError):
    pass


_ENV = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")


def expand_env(value: Any) -> Any:
    """Expand ``${VAR}`` and ``${VAR:-default}`` in every string of a parsed YAML structure."""
    if isinstance(value, str):

        def sub(match: re.Match[str]) -> str:
            name, default = match.groups()
            found = os.environ.get(name)
            if found:
                return found
            if default is not None:
                return default
            raise SpecError(f"environment variable {name} is not set (used in a pipeline YAML)")

        return _ENV.sub(sub, value)
    if isinstance(value, dict):
        return {k: expand_env(v) for k, v in value.items()}
    if isinstance(value, list):
        return [expand_env(v) for v in value]
    return value


class StepSpec(BaseModel):
    step: str  # optimize | extract | detect | validate
    use: str
    when: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)


class PipelineSpec(BaseModel):
    name: str = "pipeline"
    version: int = 1
    steps: list[StepSpec]

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> PipelineSpec:
        steps: list[StepSpec] = []
        for item in raw.get("stages", []):
            if not isinstance(item, dict) or len(item) != 1:
                raise SpecError(f"each stage must be a single-key mapping, got {item!r}")
            ((step, body),) = item.items()
            if step not in STEP_KINDS:
                raise SpecError(f"unknown step {step!r}; expected one of {sorted(STEP_KINDS)}")
            body = dict(body or {})
            if "use" not in body:
                raise SpecError(f"stage {step!r} needs `use`")
            steps.append(
                StepSpec(
                    step=step,
                    use=body.pop("use"),
                    when=body.pop("when", None),
                    params=body,
                )
            )
        return cls(name=raw.get("name", "pipeline"), version=raw.get("version", 1), steps=steps)

    @classmethod
    def from_yaml(cls, path: Path) -> PipelineSpec:
        raw = expand_env(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
        raw.setdefault("name", path.stem)
        return cls.from_dict(raw)

    def jsonable(self) -> dict[str, Any]:
        """The config as plain JSON. Live objects passed from code (a ready model...) become
        ``<ClassName>`` placeholders: YAML-defined pipelines are fully reproducible, those are not.
        """
        dumped = self.model_dump()
        return json.loads(json.dumps(dumped, default=lambda o: f"<{type(o).__name__}>"))

    def digest(self) -> str:
        """Stable hash stored with every result so a run can be tied to its exact config."""
        canonical = json.dumps(self.jsonable(), sort_keys=True)
        return hashlib.sha256(canonical.encode()).hexdigest()[:12]
