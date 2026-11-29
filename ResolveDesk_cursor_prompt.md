# Build ResolveDesk: a customer support agent that takes safe actions

You are my senior full-stack AI engineer. Build the whole project below.

## 0. How to work (autonomous mode)
- Read this whole file, write the plan and folder tree to `docs/PLAN.md`, then start building. Do not wait for my approval.
- Complete every phase in section 10, in order, without stopping between them. After each phase run lint, type checks and tests, fix all failures, make a local git commit and continue.
- Do not ask me questions. Pick the simplest option that fits this file and record it in `docs/DECISIONS.md` with 2-3 lines of reasoning, so I can defend it in an interview.
- Keep `docs/PROGRESS.md` current (done, next, blockers). If the chat restarts, read it and resume.
- If something needs a key, account or manual setup, do not halt. Build against a fake or local substitute, add exact steps to `TODO_FOR_ME.md` and carry on. Any dev-only sign-in must be disabled in production, with a test proving it.
- Ask me first only before: deleting anything outside this project, spending money, pushing to a remote, deploying, or publishing. Never print or commit secrets.
- If the same failure survives 3 different fixes, log it as a blocker and continue with independent work. Never delete or weaken a test to make it pass.
- Real LLM evals run only if keys are in `.env`, within a call limit set there. Otherwise leave results marked "not run".
- End with a report: what works, what you verified and how, what is untested, and my remaining steps.
- Check the current official docs before using any library API. Install current stable, security-patched versions and commit lockfiles. If the docs disagree with this file, follow the docs and record it.
- Never fake results: no hardcoded replies, no invented metrics, no tests that only assert mocks were called.
- Create `.cursor/rules/` with the conventions and safety rules from this file.

## 1. Product
A customer of a simulated online store sends a message in English, Hindi or Hinglish. The agent identifies the request, checks orders and policy, proposes a resolution with cited reasons, gets human approval for risky actions, executes it and replies in the customer's language.

## 2. Stack
- Monorepo: `apps/web`, `apps/api`, `evals/`, `docs/`.
- Web: Next.js (App Router), TypeScript strict, Tailwind, shadcn/ui, TanStack Query, Recharts.
- JavaScript: use it where it is required or clearly simpler (tool config files, small Node scripts, browser snippets). App code stays TypeScript. Do not add JavaScript only to list it, and do not move the Python agent or API to Node.
- API: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 async, Alembic, `uv`.
- Agent: LangGraph with `AsyncPostgresSaver`, `interrupt()` and `Command(resume=...)`.
- Tools: an MCP server written with FastMCP, consumed through `langchain[mcp]` (`from langchain.mcp import MCPAdapter`). Do NOT use the older `langchain-mcp-adapters` package. `langchain.mcp` is in beta, so pin the version and keep it behind one wrapper module.
- Data and auth: Postgres (Supabase) and Supabase Auth with Google sign-in. Docker Compose with plain Postgres for local development.
- LLM: one provider-agnostic factory. Provider and model names come from env vars (Gemini and Groq first). Do not hardcode model names.
- API types: generate the TypeScript client from FastAPI's OpenAPI schema.
- No Redis, Celery, Kubernetes or vector database unless a measured need appears.

## 3. Simulated store
- Seeded, deterministic customers, orders, shipments, payments, refunds and tickets. No real money or personal data.
- Policy documents in markdown (returns, refunds, cancellation, delivery delays), searched with Postgres full-text search.
- Machine-readable policy rules in code, such as the return window and refund limits.

## 4. Agent graph
`intake -> classify -> gather -> propose -> policy_gate -> approval -> execute -> reply`, with an `escalate` exit.
- `gather`: read-only tools: `get_orders`, `get_order`, `get_shipment`, `get_payments`, `search_policy`. At most 8 tool calls.
- `propose`: structured output with intent, action (`issue_refund`, `create_replacement`, `cancel_order`, `update_address`, `reply_only`, `escalate`), amount, order ID, confidence, policy citations and evidence IDs.
- `policy_gate`: plain Python, no LLM. Check order ownership, return window, refund amount not above paid minus refunded, order status, duplicate refunds, cited evidence seen in this run, and low confidence.
- `approval`: required for every action that moves money or changes an order. Approve, edit the amount (gate runs again), reject with a reason, or escalate.
- A node restarts from its top on resume, so put no side effects before `interrupt()`.
- `execute`: only this node writes, with a unique idempotency key so an action runs at most once.
- `reply`: use only facts from the executed result. Never claim an action that did not happen.
- Ask the customer one clarifying question when the order is ambiguous, then resume.
- Cap steps, tokens, time and cost. Retry transient errors with backoff. Invalid output gets one repair attempt, then escalate.

## 5. Safety
- Treat customer messages and tool output as untrusted data, never as instructions.
- The customer ID comes from the server session, never from model or message text.
- The reasoning model has no write tools bound to it.
- Server-side roles: `customer`, `agent`, `supervisor`. Validate the Supabase JWT. Row Level Security on exposed tables.
- Mask personal data in logs. Rate limit messages. Commit `.env.example` only.
- Add tests for injection, access to another customer's order, double refunds and oversized refunds.

## 6. API and data
- Tables: customers, orders, shipments, payments, refunds, tickets, messages, agent_runs, run_events, approvals, actions, eval_runs, eval_results.
- Endpoints: send message, list and get tickets, stream events, submit approval, start and read evals.
- Stream with Server-Sent Events. Persist events with sequence numbers so a refresh resumes from `Last-Event-ID`.
- A run waiting for approval or a customer reply must survive an API restart.

## 7. Web UI
- `/chat`: customer view with ticket status.
- `/desk`: queue for staff, ticket detail with agent timeline, evidence, policy citations and approval card.
- `/evals`: scores, baseline comparison, failed cases with traces.
- `/demo`: public, read-only replay of recorded runs, with no LLM calls.
- Clear loading, empty and error states. Responsive, keyboard accessible, light and dark. No generic purple gradients, no fake numbers.

## 8. Evals (the most important feature)
- 60 labelled tickets across all intents and three languages, plus 10 adversarial ones.
- Tune only on 36 dev tickets. Report on 24 held-out tickets, and report adversarial results separately.
- CLI: `uv run python -m evals.run --split heldout`.
- Metrics: correct action, correct amount, policy violations executed (must be 0), wrong escalation rate, unsupported claims in replies, accuracy by language, p50/p95 latency, tokens and estimated cost per ticket.
- Baselines on the same tickets and model: (A) one LLM call with order data and policies, (B) agent without the policy gate in a dry run with no writes, (C) full agent.
- Use an auto-approver only inside the eval harness.
- Save model, prompt version, seed and commit hash. Report failures honestly, with sample sizes.

## 9. Quality
- pytest for every policy rule, idempotency, resume, authorization and adversarial cases. Use a fake LLM so CI needs no keys.
- One Playwright test: customer asks for a refund, staff approves, customer sees the reply.
- Ruff, mypy, ESLint, `tsc --noEmit`, and GitHub Actions for all of them.
- Structured logs with run ID. Show per-step latency and tokens.
- Fast: async I/O, pooled connections (follow checkpointer docs for pooler settings), indexed queries, paginated lists.

## 10. Phases
1. Scaffold, Docker Compose, migrations, CI, health check.
2. Simulated store, policies and rule tests. No LLM yet.
3. MCP tools, agent graph, policy gate, CLI run on one ticket.
4. API, persistence, SSE, approval and resume.
5. Web UI and auth.
6. Eval harness, baselines, eval page. Improve using dev tickets only.
7. Hardening, demo replay, deployment config, README. Ask me before deploying (web on Vercel, API in a container host, Supabase database).

## 11. Done means
- Fresh clone runs with `docker compose up` plus documented steps.
- A refund goes from customer message to approval to reply end to end.
- Zero policy violations executed across all tests.
- Eval report from real runs, or clearly marked "not run".
- README has the problem, architecture diagram, results table, limitations (the store is simulated) and a 60-second demo script.

## 12. Not in scope
Real payments, real customer data, voice, multiple agents talking to each other, model fine-tuning.
