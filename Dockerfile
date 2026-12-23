# syntax=docker/dockerfile:1

FROM python:3.12-slim AS base

# No .pyc files, unbuffered stdout for clean container logs.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install dependencies first so the layer caches when only source changes.
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --upgrade pip && pip install ".[dev]"

COPY tests ./tests

# Run as a non-root user that owns the workdir (so pytest can write its cache).
RUN useradd --create-home --uid 1000 appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

CMD ["uvicorn", "exchange.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
