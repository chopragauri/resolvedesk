# Progress

## Done

- Local git on `main` as chopragauri. No remote.
- Phases 1–7 are implemented locally: schema and RLS, simulated store, MCP read tools, LangGraph, API with SSE and restart, web UI, eval harness, demo replay, Docker config.
- Held-out and adversarial evals were run with the fake provider. Live model evals are not run.
- `pytest` passed (53, then the eval tests brought the total higher). Web `tsc`, ESLint, and `next build` passed.
- Clarifying questions are saved on the ticket and the customer's next message resumes that run.
- Message timestamps use the wall clock so the thread and queue stay in order. Policy dates still use the simulated clock.
- Playwright: customer refund, staff approval, and the reply. 1 passed after these changes. pytest: 55 passed.
- Browser: eval page shows the held-out table (C correct action 0.875, violations 0). Demo page shows the recorded hoodie refund.

## Next

- Nothing required to run locally. Publishing and deployment are waiting on you.

## Blockers

- GitHub CLI token is invalid, so the repo was not published under chopragauri.
- Docker is not installed, so Compose was not executed here. Homebrew Postgres 16 was used instead.
