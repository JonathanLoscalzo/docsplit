# Plugins: how docsplit finds what it did not import

A plugin is a separate Python package that adds components (a detector, an OCR engine, an optimizer...) to docsplit
**without the core ever importing it**. The core does not know the plugin exists; the plugin *announces* itself and
the core asks Python what has been announced. The mechanism is the standard Python *entry points* feature, the same one
pytest, flake8 and every command-line tool use (`docsplit` itself is an entry point of the group `console_scripts`).

The bundled example is [plugins/docsplit-strands](../plugins/docsplit-strands/README.md).

## The five steps

```mermaid
flowchart TD
  A["1. pyproject.toml of the plugin<br/>declares: name → class"]
  B["2. uv sync<br/>writes entry_points.txt into .venv"]
  C["3. registry.load_entry_points()<br/>asks Python what has been announced"]
  D["4. ep.load() and register()<br/>imports the module, stores the class"]
  E["5. YAML: use: strands_multimodal<br/>looked up by name and instantiated"]
  A --> B --> C --> D --> E
  classDef plugin fill:#E1F5EE,stroke:#0F6E56,color:#085041
  classDef python fill:#F1EFE8,stroke:#5F5E5A,color:#2C2C2A
  classDef core fill:#EEEDFE,stroke:#534AB7,color:#3C3489
  class A plugin
  class B,E python
  class C,D core
```

**1. The plugin declares what it offers**, in its `pyproject.toml`:

```toml
[project.entry-points."docsplit.detectors"]
strands_multimodal = "docsplit_strands.multimodal:StrandsMultimodalDetector"
```

Read aloud: "in the group `docsplit.detectors` I offer the name `strands_multimodal`; it is the class
`StrandsMultimodalDetector` of the module `docsplit_strands.multimodal`." It is only text; nothing is imported yet.

**2. Installing stores that text.** `uv sync` installs the package and writes a metadata file in the environment:

```text
.venv/lib/python3.12/site-packages/docsplit_strands-0.1.0.dist-info/entry_points.txt
```

That file, not your `pyproject.toml`, is what Python reads at run time.

**3. The core asks.** When the registry is created (`default_registry()`), it scans one group per kind of component:

```python
for kind in KINDS:
    for ep in entry_points(group=f"docsplit.{kind}s"):
```

`entry_points` comes from the standard library (`importlib.metadata`): it looks at the metadata of everything installed
and returns the matches.

**4. The class is imported and stored.** `ep.load()` imports the module and returns the class; `register()` stores it
under `("detector", "strands_multimodal")`. The registry is a dictionary from `(kind, name)` to a factory.

**5. The YAML uses the name.** `use: strands_multimodal` makes the pipeline call
`registry.create("detector", "strands_multimodal", **params)`: it finds the class and instantiates it with the keys
written next to `use`.

Built-in components (`qpdf`, `chunked`...) are registered in code in `pipeline/defaults.py`; plugins are loaded
afterwards into the same table. For a pipeline there is no difference between the two.

## Groups

The group name is `docsplit.` plus the kind plus an `s`:

| Kind | Entry point group |
|---|---|
| `optimizer` | `docsplit.optimizers` |
| `extractor` | `docsplit.extractors` |
| `detector` | `docsplit.detectors` |
| `validator` | `docsplit.validators` |
| `llm` | `docsplit.llms` |
| `ocr_engine` | `docsplit.ocr_engines` |

## What makes it work without coupling

The contract is a `Protocol` ([extending.md](extending.md#write-a-stage)), not a base class: a component only needs
`name`, `version`, `needs`, `provides` and `async run(state, ctx)`. A plugin imports types from `docsplit.core`; the
core imports nothing from the plugin. The only link in this repository is that the development dependency group
includes `docsplit-strands` so it can be tested together.

Using plugins to give each client its own set of components: [deployment.md](deployment.md).

## Create your own

```text
my-plugin/
  pyproject.toml
  src/my_plugin/detectors.py        # the class
```

```toml
[project]
name = "my-plugin"
version = "0.1.0"
dependencies = ["docsplit"]

[project.entry-points."docsplit.detectors"]
title_regex = "my_plugin.detectors:TitleRegexDetector"
```

Install it in the same environment (`uv add --editable ./my-plugin`, or put it under `plugins/` as a workspace
member), and `use: title_regex` works in any pipeline, including from the CLI, with no change to docsplit. A complete
model-free detector to start from: [examples/custom_stage/title_regex.py](../examples/custom_stage/title_regex.py).

## See what is registered

```bash
uv run python -c "
from importlib.metadata import entry_points
for g in ('docsplit.detectors', 'docsplit.ocr_engines'):
    for ep in entry_points(group=g):
        print(g, ep.name, '->', ep.value, '|', ep.dist.name)"
```

## Things to know

1. **Reinstall after changing entry points.** Python reads the installed `entry_points.txt`. If a new name does not
   show up, run `uv sync` again.
2. **A plugin cannot replace a built-in.** The loader skips a name that is already registered, silently. A plugin that
   registers `qpdf` is ignored in favor of the built-in one. Pick unique names.
3. **A broken plugin breaks everything.** `ep.load()` imports the module; if that raises (a missing library, a syntax
   error), `default_registry()` raises and no command starts, not even pipelines that do not use the plugin.
4. **Everything is imported at start-up.** The Strands plugin imports Strands every time, which adds to start-up time.
   Optional libraries inside a plugin (like RapidOCR in `rapidocr_engine.py`) are imported lazily on first use, so the
   name registers even if the library is missing and fails only when used.
5. **Installing a plugin runs its code.** Entry points import modules. Install plugins you trust.
6. **A missing plugin is a clear error.** An unknown `use` raises `UnknownComponent` that names the available
   ones for that kind.
