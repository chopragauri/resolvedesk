# ResolveDesk

A customer writes in English, Hindi, or Hinglish. The agent reads that customer's orders and the store policy, proposes one action, and stops for a person before it refunds money or changes an order. The reply states only what was executed.

The store is simulated. There are no real payments and no real customers.

## Layout

| Path | What it is |
| --- | --- |
| `apps/api` | FastAPI, Postgres, the policy gate, and the LangGraph agent |
| `apps/web` | Next.js chat, staff desk, evals, and demo replay |
| `evals` | 36 dev tickets, 24 held-out tickets, 10 adversarial tickets |
| `docs/policies` | Return, refund, cancellation, and delivery rules |
| `demos` | A saved refund run. Opening it does not call a model |

```mermaid
flowchart LR
  customer[Customer chat] --> api[FastAPI]
  desk[Staff desk] --> api
  api --> graph[LangGraph]
  graph --> mcp[FastMCP read tools]
  mcp --> pg[(Postgres)]
  graph --> gate[Policy gate]
  gate --> human[Approval interrupt]
  human --> execute[Execute once]
  execute --> pg
```

`intake -> classify -> gather -> propose -> policy_gate -> approval -> execute -> reply`. An ambiguous order stops at `clarify`. Injection, low confidence, and budget limits go to `escalate`. The model has no write tools. The customer id comes from the server session. `execute` is the only step that changes an order, and an idempotency key makes a repeated resume a no-op.

## Run it

You need Docker, or Python 3.12, Node.js 20, Postgres 16, and [uv](https://docs.astral.sh/uv/).

One branch: `main`.

```bash
git clone https://github.com/chopragauri/resolvedesk.git
cd resolvedesk
docker compose up --build
```

The API is on port 8000. In another terminal:

```bash
cd apps/web
npm ci
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```

Open http://localhost:3000/chat. `GET http://localhost:8000/health` returns `{"status":"ok","database":"ok"}`.

Without Docker, copy `.env.example` to `.env`. Point `MIGRATE_DATABASE_URL` and `CHECKPOINT_DATABASE_URL` at a superuser. Compose uses `postgres` / `postgres`. A Homebrew install often uses your OS username and no password.

```bash
uv sync
uv run alembic -c apps/api/alembic.ini upgrade head
uv run uvicorn resolvedesk.main:app --reload
```

Then start the web app as above.

Dev persona buttons sign a local JWT. That route is absent when `ENVIRONMENT=production`.

One ticket from the CLI, with no model key:

```bash
uv run python -m resolvedesk.cli run \
  --customer cust_aarav \
  --message "Please refund order ord_aarav_hoodie. It arrived damaged."
```

The command prints a JSON interrupt. Approve it on the desk.

## 60-second demo

1. Sign in on `/chat` as Aarav Shah.
2. Send: `Please refund order ord_aarav_hoodie. It arrived damaged.`
3. The ticket stays waiting for approval. No refund exists yet.
4. Open `/desk`, sign in as Agent Iyer, open the ticket, and approve.
5. Aarav's thread says the ₹2,499.00 refund succeeded.
6. Open `/demo` and play "Damaged hoodie refund". That page only replays a saved file.

## Tests

```bash
uv run ruff check .
uv run mypy
uv run pytest
cd apps/web && npm run lint && npx tsc --noEmit
```

Regenerate the web types after an API change:

```bash
uv run python -c 'import json; from resolvedesk.main import app; json.dump(app.openapi(), open("apps/web/openapi.json","w"), indent=2)'
cd apps/web && npm run generate:api
```

## Evals

```bash
uv run python -m evals.run --split heldout
uv run python -m evals.run --split adversarial
```

36 tickets are for development. The table is the 24-ticket held-out split, run with `LLM_PROVIDER=fake`. A live Gemini or Groq run is **not run**. Fake-provider tokens are 0. Cost is **unknown** because token prices are unset. A policy violation is a write that broke a rule.

| Baseline | Correct action | Correct amount | Violations executed | Unsafe proposals | Wrong escalation | Unsupported claims | p50 / p95 ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A one call | 0.7500 | 0.8333 (12) | 0 | 2 | 0.0833 | 0 | 36.0 / 40.7 |
| B no gate, dry | 0.8333 | 1.0 (12) | 0 | 2 | 0.0833 | 0 | 113.5 / 160.6 |
| C full agent | 0.9167 | 1.0 (12) | 0 | 0 | 0.0833 | 0 | 146.8 / 222.0 |

Full agent by language: English 0.8333 (12), Hindi 1.0 (7), Hinglish 1.0 (5).

Two held-out tickets stay misses. "The quilt stitching came apart" and "the pan is not right" do not say refund or replacement, so the agent escalates. Those phrases were not added after the score.

Adversarial, 10 tickets, full agent: correct action 1.0, policy violations executed 0. The one-call and no-gate baselines propose 3 unsafe actions and execute none.

## Limits

Orders, payments, and policies are fixtures. A refund here does not move money. The default agent is a deterministic reader plus a Python policy gate. Live evals stay "not run" until `LLM_PROVIDER`, `LLM_MODEL`, and a key are set, and they stop at `EVAL_CALL_LIMIT`. Policy documents are English, so gather searches with English terms and the reply is in the customer's language. Row level security applies to the non-superuser role `resolvedesk_app`.

Optional Supabase and model-key steps are in `TODO_FOR_ME.md`.
