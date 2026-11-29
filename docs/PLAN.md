# ResolveDesk plan

Autonomous build. Decisions that are not spelled out in the prompt are recorded in `docs/DECISIONS.md`.

## Folder tree

```
resolvedesk/
  apps/api/                 FastAPI, store, policy gate, LangGraph agent, MCP server
    src/resolvedesk/
    alembic/
    tests/
    Dockerfile
  apps/web/                 Next.js desk: chat, staff queue, evals, demo replay
  evals/                    labelled cases, baselines, CLI runner
  demos/                    recorded runs for /demo (no LLM calls)
  docs/policies/            returns, refunds, cancellation, delivery
  docker/                   Postgres init
  .github/workflows/ci.yml
  .cursor/rules/
  docker-compose.yml
```

## Phases

1. Scaffold, Compose, Alembic schema and RLS, CI, `/health`.
2. Deterministic catalog, policy markdown, full-text search, machine-readable rules and tests.
3. In-process FastMCP read tools behind `MCPAdapter`, LangGraph (`interrupt` / `Command`), policy gate, one-ticket CLI.
4. Tickets, SSE with sequence numbers, approval and customer-reply resume, Postgres checkpointer.
5. Web UI, dev auth that is impossible in production, Supabase JWT verification.
6. 36/24/10 eval split, baselines A/B/C, eval page. Tune only on dev.
7. Demo replay, deployment notes, Playwright, README.

## Agent

`intake -> classify -> gather -> propose -> policy_gate -> approval -> execute -> reply`, plus `clarify` and `escalate`.

The model never receives write tools. `customer_id` is injected by the API from the verified session. `execute` is the only node that changes orders, payments, refunds, or shipments, and it does that under an idempotency key after the gate has passed again.

## Local run

Postgres 16. Without Docker, Homebrew Postgres is the stand-in. `docker compose up` is the documented path.
