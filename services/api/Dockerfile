# The API and its DBOS workflows, one deployable (ADR 0005). Build from the repository root:
#   docker build -f services/api/Dockerfile -t pa-sakha-api .
# The same image runs migrations: `python -m alembic -c /app/migrate/alembic.ini upgrade head`.
FROM ghcr.io/astral-sh/uv:0.11.13 AS uv

FROM python:3.14-slim AS build
COPY --from=uv /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
# Every workspace member's metadata, so the lockfile resolves; only the API's code is copied.
COPY pyproject.toml uv.lock ./
COPY packages/core-py/pyproject.toml packages/core-py/
COPY services/api/pyproject.toml services/api/
COPY services/pilot-bot/pyproject.toml services/pilot-bot/
COPY evals/pyproject.toml evals/
RUN uv sync --locked --no-dev --package pa-sakha-api --no-install-workspace
COPY packages/core-py/src packages/core-py/src
COPY services/api/src services/api/src
RUN uv sync --locked --no-dev --package pa-sakha-api --no-editable

FROM python:3.14-slim
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app
COPY --from=build /app/.venv /app/.venv
COPY packages/core-py/alembic.ini /app/migrate/alembic.ini
COPY packages/core-py/migrations /app/migrate/migrations
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"]
CMD ["python", "-m", "pa_sakha_api", "--host", "0.0.0.0", "--port", "8000"]
