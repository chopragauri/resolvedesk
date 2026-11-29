# Steps that need you

## Publish the git repo under chopragauri

GitHub CLI on this machine has an invalid token, so nothing was pushed and no collaborator was added.

```bash
gh auth login -h github.com -u chopragauri
gh repo create chopragauri/resolvedesk --private --source=. --remote=origin
git push -u origin main
```

Do not add another GitHub account as a collaborator unless you want one.

## Supabase

1. Create a project and a database password.
2. Put the direct connection string (port 5432) in `CHECKPOINT_DATABASE_URL` and `MIGRATE_DATABASE_URL`.
3. Put the application URL in `DATABASE_URL`. Use a non-superuser role equivalent to `resolvedesk_app`.
4. If you use the transaction pooler (port 6543) for the API, set `CHECKPOINT_PREPARE_THRESHOLD=none` and keep the checkpointer on the direct connection.
5. Enable Google provider. Set `SUPABASE_URL`, `SUPABASE_JWT_SECRET` or `SUPABASE_JWKS_URL`.
6. Set `ENVIRONMENT=production` on the API. Dev persona sign-in stays off even if `DEV_AUTH_ENABLED` is left true.

## LLM keys

Leave `LLM_PROVIDER=fake` for the scripted agent. For a live model:

```bash
LLM_PROVIDER=gemini   # or groq
LLM_MODEL=            # required, choose the current model you want
GOOGLE_API_KEY=       # or GROQ_API_KEY
LLM_INPUT_USD_PER_MILLION=
LLM_OUTPUT_USD_PER_MILLION=
EVAL_CALL_LIMIT=20
```

Without a key, eval reports stay on the fake provider and live-model rows stay "not run".

## Docker

Docker is not installed here. With Docker Desktop or Colima:

```bash
docker compose up -d
uv run alembic -c apps/api/alembic.ini upgrade head
uv run python -m resolvedesk.cli seed
```

Change `MIGRATE_DATABASE_URL` and `CHECKPOINT_DATABASE_URL` to `postgresql://postgres:postgres@localhost:5432/resolvedesk` when using Compose, because the superuser is `postgres`, not your macOS username.
