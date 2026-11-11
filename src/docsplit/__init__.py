"""docsplit: modular, asyncio-first pipelines for splitting multi-document PDF packets."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("docsplit")
except PackageNotFoundError:  # running from a source tree without install
    __version__ = "0.3.0"
