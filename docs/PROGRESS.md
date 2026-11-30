# Progress

## Done

- One branch, `main`, tracking `origin/main` on https://github.com/chopragauri/resolvedesk.
- Phases 1–7: schema and RLS, simulated store, MCP read tools, LangGraph, API with SSE and restart, web UI, evals, demo replay, Docker config.
- Held-out eval re-run after the policy-question fix: full agent 0.9167, policy violations executed 0. Live model evals are not run.
- Clarifying questions resume the same run. The desk shows recorded evidence without street addresses.
- The web message type is generated from the FastAPI OpenAPI schema.

## Next

- Optional Supabase and a live model, listed in `TODO_FOR_ME.md`.

## Blockers

- Docker was not executed in this workspace. The Compose file is the public run path.
