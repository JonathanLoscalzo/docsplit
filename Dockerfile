# Core image: the docsplit HTTP API over local paths (no accounts, no Supabase).
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS build
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY plugins ./plugins
COPY products ./products
RUN uv sync --frozen --no-dev --no-editable --extra api --extra pdf --package docsplit

FROM python:3.12-slim-bookworm
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY examples ./examples
ENV PATH="/app/.venv/bin:$PATH"
RUN useradd --create-home app
USER app
EXPOSE 8000
CMD ["docsplit", "serve", "--host", "0.0.0.0", "--pipelines", "examples/pipelines"]
