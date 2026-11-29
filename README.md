# ResolveDesk

A support agent for a simulated store. It proposes a resolution, asks a person before it moves money or changes an order, and replies in English, Hindi, or Hinglish.

The store is fake. There is no real payment and no real customer data. Architecture, the eval table, and the demo script are filled in after the later phases have actually been run.

## Phase 1

```bash
docker compose up -d
cp .env.example .env
uv sync
uv run alembic -c apps/api/alembic.ini upgrade head
uv run uvicorn resolvedesk.main:app --app-dir apps/api/src --reload
```

`GET /health` returns `{"status":"ok","database":"ok"}`.
