"""``docsplit-api``: the product API process (core pipelines + Supabase auth/storage/db)."""

from __future__ import annotations

import argparse
import asyncio
import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI

from docsplit.clients.api import create_app
from docsplit.pipeline.defaults import default_registry
from docsplit.pipeline.loader import load_pipelines
from docsplit.pipeline.tracing import tracer_factory_from_env
from docsplit.service import SplitService
from docsplit_api.runs import Supabase, reap_forever, runs_router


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
    # Runs older than this that never finished are marked failed (the process was recycled or crashed mid-run).
    max_age = timedelta(minutes=float(os.environ.get("RUN_MAX_MINUTES", "90")))
    interval_s = float(os.environ.get("RUN_REAP_INTERVAL_S", "300"))

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        reaper = asyncio.create_task(reap_forever(db, max_age=max_age, interval_s=interval_s))
        yield
        reaper.cancel()

    app = create_app(service, routers=[runs_router(service, db)], lifespan=lifespan)
    uvicorn.run(app, host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
