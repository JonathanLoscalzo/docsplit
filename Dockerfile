FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS build
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY plugins ./plugins
RUN uv sync --frozen --no-dev --no-editable --extra api --extra pdf --package docsplit --package docsplit-litellm

FROM python:3.12-slim-bookworm
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY deploy/pipelines ./pipelines
COPY examples ./examples
ENV PATH="/app/.venv/bin:$PATH"
RUN useradd --create-home app
USER app
# Cloud Run injects PORT; SUPABASE_URL/SUPABASE_SERVICE_KEY/CREDENTIALS_KEY enable the web API (/v1/runs)
ENV PORT=8000
EXPOSE 8000
CMD ["sh", "-c", "exec docsplit serve --host 0.0.0.0 --port $PORT --pipelines ${PIPELINES_DIR:-pipelines} --no-save"]
