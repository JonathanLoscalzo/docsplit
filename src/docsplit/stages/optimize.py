"""Optimization stages. An optimizer is opportunistic: it may never make a run fail."""

from __future__ import annotations

import asyncio
import functools
import importlib.util
import shutil
import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from docsplit.core import pdfium
from docsplit.core.context import Context
from docsplit.core.metrics import Metrics
from docsplit.core.stage import Stage, StageResult
from docsplit.core.types import State

Runner = Callable[[list[str], float], Awaitable[str]]
PageCounter = Callable[[Path], int]
_MIB = 1024 * 1024


def _make_workdir() -> Path:
    """A private temp dir for one optimizer run (typed helper: to_thread loses mkdtemp's overloads)."""
    return Path(tempfile.mkdtemp(prefix="docsplit-opt-"))


class NoopOptimizer:
    name = "noop"
    version = "1"
    needs: frozenset[str] = frozenset({"packet"})
    provides: frozenset[str] = frozenset()

    async def run(self, state: State, ctx: Context) -> StageResult:
        return StageResult(notes={"status": "noop"})


async def exec_tool(command: list[str], timeout_s: float, ok_codes: tuple[int, ...] = (0,)) -> str:
    """Run an external tool without blocking the loop. Returns a status string, never raises."""
    try:
        proc = await asyncio.create_subprocess_exec(  # nosec B603 - argv list, no shell
            *command,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
    except FileNotFoundError:
        return "missing"
    except OSError:
        return "os_error"
    try:
        code = await asyncio.wait_for(proc.wait(), timeout_s)
    except TimeoutError:
        proc.kill()
        await proc.wait()
        return "timeout"
    return "ok" if code in ok_codes else f"exit_{code}"


class CommandOptimizer:
    """Wraps an external optimizer and never trusts its output.

    ``command`` is an argv list with ``{input}`` and ``{output}`` placeholders. The tool writes
    into a private temp directory that the pipeline deletes when the run ends. The result is kept
    only if the tool succeeded, the file shrank and (when pages can be counted) the page count
    held. ``check_pages=None`` means "check if pypdfium2 is installed".
    """

    name = "command"
    version = "1"
    needs: frozenset[str] = frozenset({"packet"})
    provides: frozenset[str] = frozenset({"packet"})

    def __init__(
        self,
        *,
        command: list[str],
        timeout_s: float = 120.0,
        runner: Runner | None = None,
        ok_codes: tuple[int, ...] = (0,),
        page_counter: PageCounter | None = None,
        check_pages: bool | None = None,
    ) -> None:
        self.command = command
        self.timeout_s = timeout_s
        self._runner: Runner = runner or functools.partial(exec_tool, ok_codes=ok_codes)
        if page_counter is None:
            if check_pages is None:
                check_pages = importlib.util.find_spec("pypdfium2") is not None
            page_counter = pdfium.page_count if check_pages else None
        self._page_counter = page_counter

    async def run(self, state: State, ctx: Context) -> StageResult:
        packet = state.packet
        src = Path(packet.uri)
        workdir = await asyncio.to_thread(_make_workdir)
        out = workdir / f"{src.stem}.opt{src.suffix}"
        argv = [a.format(input=str(src), output=str(out)) for a in self.command]

        async with ctx.limits("cpu"):
            status = await self._runner(argv, self.timeout_s)
            if status == "ok":
                status = await self._validate(src=src, out=out)

        if status != "ok":
            await asyncio.to_thread(shutil.rmtree, workdir, True)
            return StageResult(notes={"status": status})

        ctx.on_cleanup(functools.partial(shutil.rmtree, workdir, True))
        new_size = await asyncio.to_thread(lambda: out.stat().st_size)
        return StageResult(
            update={"packet": packet.model_copy(update={"uri": str(out), "size_bytes": new_size})},
            metrics=Metrics(bytes_in=packet.size_bytes, bytes_out=new_size),
            notes={"status": "ok"},
        )

    async def _validate(self, *, src: Path, out: Path) -> str:
        return await asyncio.to_thread(self._check_files, src, out)

    def _check_files(self, src: Path, out: Path) -> str:
        """Blocking checks (stat, page count): always called from a worker thread."""
        if not out.exists():
            return "no_output"
        if out.stat().st_size >= src.stat().st_size:
            return "grew"
        if self._page_counter is not None:
            try:
                same = self._page_counter(out) == self._page_counter(src)
            except (OSError, ValueError):
                return "unreadable"
            if not same:
                return "page_mismatch"
        return "ok"


class QpdfOptimizer(CommandOptimizer):
    """qpdf: slower on big files, very robust. Exit code 3 means "wrote output with warnings"."""

    name = "qpdf"

    def __init__(self, *, binary: str = "qpdf", **kwargs: Any) -> None:
        super().__init__(
            command=[
                binary,
                "--object-streams=generate",
                "--compress-streams=y",
                "--recompress-flate",
                "{input}",
                "{output}",
            ],
            ok_codes=(0, 3),
            **kwargs,
        )


class PdfcpuOptimizer(CommandOptimizer):
    """pdfcpu: fast Go binary, optional in most environments (status ``missing`` if absent)."""

    name = "pdfcpu"

    def __init__(self, *, binary: str = "pdfcpu", **kwargs: Any) -> None:
        super().__init__(command=[binary, "optimize", "{input}", "{output}"], **kwargs)


class ChainOptimizer:
    """Tries optimizers in order on the original file and keeps the smallest valid result.

    With ``target_mb`` it stops as soon as the best result is small enough, so the slow tool only
    runs when the fast one was not enough. If every optimizer fails the original is kept.
    """

    name = "chain"
    version = "1"
    needs: frozenset[str] = frozenset({"packet"})
    provides: frozenset[str] = frozenset({"packet"})

    def __init__(self, *, stages: list[Stage], target_mb: float | None = None) -> None:
        self.stages = stages
        self.target_mb = target_mb

    async def run(self, state: State, ctx: Context) -> StageResult:
        best: StageResult | None = None
        winner = ""
        attempts: list[dict[str, Any]] = []
        for stage in self.stages:
            result = await stage.run(state, ctx)
            size = result.update["packet"].size_bytes if "packet" in result.update else None
            attempts.append({"use": stage.name, "status": result.notes.get("status"), "size_bytes": size})
            if size is not None and (best is None or size < best.update["packet"].size_bytes):
                best = result
                winner = stage.name
            if (
                best is not None
                and self.target_mb is not None
                and best.update["packet"].size_bytes / _MIB <= self.target_mb
            ):
                break
        notes: dict[str, Any] = {"status": "ok" if best else "none", "attempts": attempts, "winner": winner}
        if best is None:
            return StageResult(notes=notes)
        return StageResult(update=best.update, metrics=best.metrics, notes=notes)
