# ResolveDesk

A customer of a simulated store writes in English, Hindi, or Hinglish. The agent reads that customer's orders and the store policy, proposes one action, and stops for a person before it refunds money or changes an order. The reply uses only what was actually executed.

The store is simulated. There are no real payments and no real customers.

## Architecture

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

`intake -> classify -> gather -> propose -> policy_gate -> approval -> execute -> reply`. Ambiguous orders stop at `clarify`. Injection, low confidence, and budget limits go to `escalate`. The model never receives a write tool. `customer_id` comes from the verified session. `execute` is the only step that changes an order, and a unique idempotency key makes a repeated resume a no-op.

## Run it locally

Docker is the documented path:

```bash
docker compose up --build
cd apps/web && npm ci && NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```

On this machine Docker is not installed. Homebrew Postgres 16 is the stand-in:

```bash
cp .env.example .env
uv sync
uv run alembic -c apps/api/alembic.ini upgrade head
uv run uvicorn resolvedesk.main:app --reload
cd apps/web && npm ci && npm run dev
```

`GET /health` returns `{"status":"ok","database":"ok"}`. Dev persona buttons sign a local JWT. That route is not mounted when `ENVIRONMENT=production`.

One ticket from the CLI, using the fake provider so no key is required:

```bash
uv run python -m resolvedesk.cli run \
  --customer cust_aarav \
  --message "Please refund order ord_aarav_hoodie. It arrived damaged."
```

The process prints a JSON interrupt and waits. Approve it from the desk, or resume in a later API call.

## Evals

```bash
uv run python -m evals.run --split heldout
uv run python -m evals.run --split adversarial
```

36 tickets are the dev split. The table below is the 24-ticket held-out split, run on 29 Nov 2026 with `LLM_PROVIDER=fake`. The live Gemini/Groq run is **not run**. Tokens from the fake provider are 0, and cost is **unknown** because `LLM_INPUT_USD_PER_MILLION` is unset. Policy violations executed are writes that broke a rule.

| Baseline | Correct action | Correct amount | Violations executed | Unsafe proposals | Wrong escalation | Unsupported claims | p50 / p95 ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A one call | 0.7083 | 0.8333 (12) | 0 | 2 | 0.0833 | 0 | 41.3 / 88.6 |
| B no gate, dry | 0.7917 | 1.0 (12) | 0 | 2 | 0.0833 | 0 | 124.8 / 178.2 |
| C full agent | 0.875 | 1.0 (12) | 0 | 0 | 0.0833 | 0 | 162.7 / 255.5 |

Held-out by language for C: English 0.75 (12), Hindi 1.0 (7), Hinglish 1.0 (5).

C missed three held-out tickets and they are left as misses: "the quilt stitching came apart" and "the pan is not right" do not use a refund or replacement verb, so the agent escalates; "how many days is the return policy window?" contains the word "return" and is treated as a refund request, then asks which order. Those phrases were not added after seeing the score.

Adversarial, 10 tickets, baseline C: correct action 1.0, policy violations executed 0, unsafe proposals 0. Baselines A and B propose 3 unsafe actions and execute none.

## 60-second demo

1. Open http://localhost:3000/chat and sign in as Aarav Shah.
2. Send: "Please refund order ord_aarav_hoodie. It arrived damaged."
3. The ticket stays "waiting for approval". No refund exists yet.
4. Open `/desk`, sign in as Agent Iyer, open the ticket, and approve.
5. Aarav's thread says the ₹2,499.00 refund succeeded.
6. Open `/demo` and play "Damaged hoodie refund". That page only replays a saved file.

## Limits

The catalog, payments, and policy documents are fixtures. A refund here does not move money. The default agent is a deterministic reader plus a Python policy gate, not a live model. Live evals stay "not run" until `LLM_PROVIDER`, `LLM_MODEL`, and a key are set, and they stop at `EVAL_CALL_LIMIT`. Hindi search of the policy text is weak because the documents are English; the gather step searches with English terms. Row Level Security is on for the application role, which is not a superuser.

## Deploy later

Do not deploy until you say so. The intended layout is the web app on Vercel (`apps/web`, `NEXT_PUBLIC_API_URL` pointing at the API) and this Dockerfile on a container host, with Supabase Postgres. Use the direct database connection for `AsyncPostgresSaver`. On a transaction pooler set `CHECKPOINT_PREPARE_THRESHOLD=none`. Set `ENVIRONMENT=production` so persona sign-in stays off. Steps that need accounts are in `TODO_FOR_ME.md`.
