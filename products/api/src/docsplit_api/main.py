"""``docsplit-api``: the product API process (core pipelines + Supabase auth/storage/db)."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from dotenv import load_dotenv

from docsplit.clients.api import create_app
from docsplit.pipeline.defaults import default_registry
from docsplit.pipeline.loader import load_pipelines
from docsplit.pipeline.tracing import tracer_factory_from_env
from docsplit.service import SplitService
from docsplit_api.runs import Supabase, runs_router


class Args(argparse.Namespace):
    """Typed view of the parsed command line."""

    pipelines: Path
    host: str
    port: int


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(prog="docsplit-api", description=__doc__)
    parser.add_argument("--pipelines", type=Path, default=Path("products/api/pipelines"))
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    args = parser.parse_args(argv, namespace=Args())

    import uvicorn  # optional extra of the core, installed with this package

    pipelines = load_pipelines(args.pipelines, default_registry(), tracer_factory=tracer_factory_from_env())
    service = SplitService(pipelines)
    db = Supabase(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])
    uvicorn.run(create_app(service, routers=[runs_router(service, db)]), host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
