# Optional setup

The app runs with `docker compose up --build` and `LLM_PROVIDER=fake`. Nothing in this file is required for the local demo.

## Supabase

1. Create a project.
2. Put the direct connection string (port 5432) in `CHECKPOINT_DATABASE_URL` and `MIGRATE_DATABASE_URL`.
3. Put the application URL in `DATABASE_URL`. Use a non-superuser role equivalent to `resolvedesk_app`.
4. If the API uses the transaction pooler (port 6543), set `CHECKPOINT_PREPARE_THRESHOLD=none` and keep the checkpointer on the direct connection.
5. Enable the Google provider. Set `SUPABASE_URL` and either `SUPABASE_JWT_SECRET` or `SUPABASE_JWKS_URL`.
6. Set `ENVIRONMENT=production`. Dev persona sign-in stays off even if `DEV_AUTH_ENABLED` is true.

## A live model

```bash
LLM_PROVIDER=gemini   # or groq
LLM_MODEL=            # required; pick the current model you want
GOOGLE_API_KEY=       # or GROQ_API_KEY
LLM_INPUT_USD_PER_MILLION=
LLM_OUTPUT_USD_PER_MILLION=
EVAL_CALL_LIMIT=20
```

Without a key, eval reports stay on the fake provider and a live-model run stays "not run".
