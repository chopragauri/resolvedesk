FROM python:3.12-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /uvx /bin/
WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
COPY apps/api apps/api
COPY evals evals
COPY docs docs
COPY demos demos

RUN uv sync --frozen --no-dev --all-packages
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

EXPOSE 8000
CMD ["sh", "-c", "alembic -c apps/api/alembic.ini upgrade head && uvicorn resolvedesk.main:app --host 0.0.0.0 --port 8000"]
