# Product API image. Build from the repo root:  docker build -f products/api/Dockerfile .
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS build
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY plugins ./plugins
COPY products/api ./products/api
RUN uv sync --frozen --no-dev --no-editable --package docsplit-api

FROM python:3.12-slim-bookworm
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY products/api/pipelines ./pipelines
ENV PATH="/app/.venv/bin:$PATH"
RUN useradd --create-home app
USER app
# Cloud Run injects PORT. Needs SUPABASE_URL, SUPABASE_SERVICE_KEY and CREDENTIALS_KEY.
ENV PORT=8000
EXPOSE 8000
CMD ["sh", "-c", "exec docsplit-api --host 0.0.0.0 --port $PORT --pipelines ${PIPELINES_DIR:-pipelines}"]
