"""Fitness function: layers only depend downwards and stages never import each other."""

from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src" / "docsplit"
LAYER = {
    "core": 0,
    "stages": 1,
    "testing": 1,
    "otel": 1,
    "pipeline": 2,
    "harness": 3,
    "service": 3,
    "clients": 4,
}


def _imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
        elif isinstance(node, ast.Import):
            names += [a.name for a in node.names]
    return [n for n in names if n == "docsplit" or n.startswith("docsplit.")]


def _package(path: Path) -> str:
    rel = path.relative_to(SRC)
    return rel.parts[0] if len(rel.parts) > 1 else rel.stem


def test_layers_depend_downwards_only() -> None:
    offenders = []
    for path in SRC.rglob("*.py"):
        pkg = _package(path)
        if pkg not in LAYER:
            continue
        for module in _imports(path):
            target = module.split(".")[1] if "." in module else ""
            if target in LAYER and target != pkg and LAYER[target] >= LAYER[pkg]:
                offenders.append(f"{path.relative_to(SRC)} imports {module}")
    assert not offenders, offenders


def test_stage_modules_do_not_import_each_other() -> None:
    offenders = []
    for path in (SRC / "stages").glob("*.py"):
        for module in _imports(path):
            parts = module.split(".")
            if len(parts) >= 3 and parts[1] == "stages" and not parts[2].startswith("_") and parts[2] != "prompts":
                offenders.append(f"{path.name} imports {module}")
    assert not offenders, offenders
