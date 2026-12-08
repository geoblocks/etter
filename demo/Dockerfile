FROM python:3.15-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq5 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.11.1 /uv /usr/local/bin/uv

WORKDIR /app

FROM base AS builder-runtime

COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --frozen --no-dev --extra demo --extra postgis --no-install-project

COPY etter/ ./etter/
RUN uv sync --frozen --no-dev --extra demo --extra postgis --no-editable

FROM base AS builder-loader

COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --frozen --no-dev --extra loader --no-install-project

COPY etter/ ./etter/
RUN uv sync --frozen --no-dev --extra loader --no-editable

FROM base AS loader

ENV PATH="/app/.venv/bin:$PATH"

COPY --from=builder-loader /app/.venv /app/.venv
COPY scripts/load_data_postgis.py ./scripts/load_data_postgis.py

RUN useradd --system --uid 10001 --create-home app \
    && chown -R app:app /app

USER 10001

ENTRYPOINT ["python", "scripts/load_data_postgis.py"]

FROM base AS runtime

ENV PATH="/app/.venv/bin:$PATH"

COPY --from=builder-runtime /app/.venv /app/.venv
COPY demo/main.py ./demo/main.py
COPY demo/app/ ./demo/app/
COPY demo/static/ ./demo/static/

RUN useradd --system --uid 10001 --create-home app \
    && chown -R app:app /app

USER 10001

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3)"

CMD ["uvicorn", "demo.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
