# Product API image. Build from the repo root:  docker build -f products/api/Dockerfile .
# With OCR for scanned PDFs (bigger):            docker build -f products/api/Dockerfile --build-arg WITH_OCR=1 .
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS build
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY plugins ./plugins
COPY products/api ./products/api
ARG WITH_OCR=
RUN uv sync --frozen --no-dev --no-editable --package docsplit-api ${WITH_OCR:+--extra ocr}
# RapidOCR downloads its models on first use; do it now, the runtime user cannot write to the venv.
RUN if [ -n "$WITH_OCR" ]; then .venv/bin/python -c "from rapidocr import RapidOCR; RapidOCR()"; fi

FROM python:3.12-slim-bookworm
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
ARG WITH_OCR=
COPY products/api/pipelines ./pipelines
COPY products/api/pipelines-ocr ./pipelines-ocr
RUN if [ -n "$WITH_OCR" ]; then mv pipelines-ocr/*.yaml pipelines/; fi && rm -rf pipelines-ocr
ENV PATH="/app/.venv/bin:$PATH"
RUN useradd --create-home app
USER app
# Cloud Run injects PORT. Needs SUPABASE_URL, SUPABASE_SERVICE_KEY and CREDENTIALS_KEY.
ENV PORT=8000
EXPOSE 8000
CMD ["sh", "-c", "exec docsplit-api --host 0.0.0.0 --port $PORT --pipelines ${PIPELINES_DIR:-pipelines}"]
