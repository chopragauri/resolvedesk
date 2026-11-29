# Decisions

## Repository identity

Commits use the existing git identity `chopragauri <chopra.gauri06@gmail.com>`. No second author or contributor is added. GitHub CLI is logged out (invalid token), so the remote under `chopragauri` is not created. Publish steps are in `TODO_FOR_ME.md`.

## Python 3.12 and Node 20

The prompt asks for Python 3.12. The default `python3` on this machine is 3.14, so the project pins 3.12 via `uv` and `.python-version`. Next.js 16 requires Node `>=20.9`. The default Node is 18, so the web app uses Homebrew `node@20` (v20.20.2).

## Local Postgres instead of Docker for verification

Docker is not installed. Tests and the local API use Homebrew PostgreSQL 16, which is already running. `docker-compose.yml` is still the setup a fresh clone with Docker should use. The application role `resolvedesk_app` is `NOSUPERUSER NOBYPASSRLS` so Row Level Security actually applies. Migrations run as a superuser because creating the role and the LangGraph checkpoint tables requires it.

## Schema

Staff accounts live in `customers.role` (`customer`, `agent`, `supervisor`). The prompt listed no separate users table, and every actor needs the same identity for RLS. `policy_documents` is an extra table because Postgres full-text search needs rows. Checkpoint tables belong to LangGraph and are created by `AsyncPostgresSaver.setup()`.

Amounts are integer paise. The simulated clock is `SIM_NOW` (default 2026-06-15T12:00:00Z) so the 30-day return window does not depend on the wall clock.

## Safety split

The proposer turns a customer message into a structured action. It treats the message as data, including refusing prompt injection, but it does not enforce refund limits. `policy_gate` is plain Python and is the only component allowed to authorize a mutation. `execute` runs the gate again and writes inside one transaction keyed by an idempotency hash. A denial becomes a factual reply. Low confidence, injection, and exhausted budgets escalate to a person.

Customer-facing replies are rendered from the execution record and the gate reason codes. A live model may phrase that fact sheet, then a claim checker rejects unsupported successes. The fake provider used in CI renders the fact sheet directly and does not pretend the text came from Gemini or Groq.

## MCP and models

Read tools are a FastMCP server consumed in-process through `langchain.mcp.MCPAdapter`, which is beta. The import lives only in `resolvedesk.mcp_bridge`. `langchain-mcp-adapters` is not used. Write tools are not registered.

`LLM_PROVIDER` is `fake`, `gemini`, or `groq`. Gemini is mapped to LangChain's `google_genai` provider inside the factory. The model id is `LLM_MODEL` and is never hardcoded. Cost is computed only when token prices are set; otherwise the report says unknown.

## Auth

Dev personas sign a local HS256 JWT. `Settings.dev_login_allowed()` is false whenever `ENVIRONMENT=production`, even if `DEV_AUTH_ENABLED=true`. Production tokens are Supabase JWTs (HS256 shared secret, or JWKS when `SUPABASE_JWKS_URL` is set). Agents may approve refunds up to ₹5,000. Above that only a supervisor may approve. The limit is enforced on the approval route, not by the model.

## Checkpointer pool

`AsyncPostgresSaver.from_conn_string` currently hardcodes `prepare_threshold=0`, which breaks Supavisor in transaction mode. The app builds its own `AsyncConnectionPool` with `autocommit`, `dict_row`, and `CHECKPOINT_PREPARE_THRESHOLD` (`0` locally, `none` on a transaction pooler). Official docs still say to call `setup()` once.

## Evals

The same naive proposer is used for baseline A (one call), baseline B (graph without the gate, no writes), and baseline C (full graph, auto-approver, writes). The harness is the only place that auto-approves. Held-out tickets are not used to add special cases. Real provider calls run only when a key is present, and stop at `EVAL_CALL_LIMIT`.
