"""Runtime configuration. Model names and secrets come from the environment."""

from datetime import UTC, datetime
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "local"
    database_url: str = "postgresql+asyncpg://resolvedesk_app:resolvedesk_app@localhost:5432/resolvedesk"
    migrate_database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/resolvedesk"
    checkpoint_database_url: str = "postgresql://postgres:postgres@localhost:5432/resolvedesk"
    checkpoint_prepare_threshold: str = "0"

    seed_on_start: bool = True
    sim_now: datetime = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)

    dev_auth_enabled: bool = True
    dev_jwt_secret: str = "dev-only-change-me-not-for-production"
    supabase_url: str = ""
    supabase_jwt_secret: str = ""
    supabase_jwks_url: str = ""

    llm_provider: str = "fake"
    llm_model: str = ""
    google_api_key: str = ""
    groq_api_key: str = ""
    llm_input_usd_per_million: float | None = None
    llm_output_usd_per_million: float | None = None
    eval_call_limit: int = 20

    web_origin: str = "http://localhost:3000"
    cors_origins: str = "http://localhost:3000"

    prompt_version: str = "2026.11.29"
    max_steps: int = 12
    max_tool_calls: int = 8
    max_tokens: int = 8000
    max_runtime_seconds: float = 30
    max_cost_usd: float = 0.50
    min_confidence: float = 0.6
    return_window_days: int = 30
    agent_refund_limit_cents: int = 500_000
    rate_limit_messages: int = 20
    rate_limit_window_seconds: int = 600
    log_level: str = "INFO"

    app_db_password: str = Field(default="resolvedesk_app")

    def dev_login_allowed(self) -> bool:
        """Dev sign-in cannot be turned on in production, even if the flag is set."""

        return self.environment != "production" and self.dev_auth_enabled

    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    def prepare_threshold(self) -> int | None:
        raw = self.checkpoint_prepare_threshold.strip().lower()
        if raw in {"none", "null"}:
            return None
        return int(raw)

    def llm_configured(self) -> bool:
        if self.llm_provider == "gemini":
            return bool(self.google_api_key and self.llm_model)
        if self.llm_provider == "groq":
            return bool(self.groq_api_key and self.llm_model)
        return False


@lru_cache
def get_settings() -> Settings:
    return Settings()
