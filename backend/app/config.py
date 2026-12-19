from functools import lru_cache
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_secret: str = ""

    app_secret_key: str = "dev-only-change-me"
    live_intent_ttl_seconds: int = 300

    database_url: str = ""

    finnhub_api_key: str | None = None
    poll_interval_seconds: float = 3.0
    quote_cache_ttl_seconds: int = 5
    candle_cache_ttl_seconds: int = 30

    frontend_origin: str = "http://localhost:3000,https://tiberius.vercel.app,https://tiberius-web.vercel.app"
    environment: str = "development"

    ai_model_path: str = "data/ai_model.json"
    ai_base_model_path: str = "models/tiberius_market_model.json"
    ai_market_snapshot_path: str = "models/market_snapshot.json"
    ai_nightly_learning: bool = True
    ai_model_key: str = ""
    ai_max_universe: int = 40
    ai_history_range: str = "5y"

    llm_provider: str = ""
    llm_base_url: str = ""
    llm_api_key: str | None = None
    llm_model: str = ""
    anthropic_api_key: str | None = None
    anthropic_version: str = "2026-10-21"
    anthropic_model: str = Field("claude-haiku-5-5", validation_alias=AliasChoices("anthropic_model", "claude_model"))
    llm_effort: str = Field("medium", validation_alias=AliasChoices("llm_effort", "claude_effort"))
    llm_reasoning_effort: str = ""
    llm_max_tokens: int = Field(8000, validation_alias=AliasChoices("llm_max_tokens", "claude_max_tokens"))
    llm_max_tool_rounds: int = Field(6, validation_alias=AliasChoices("llm_max_tool_rounds", "claude_max_tool_rounds"))
    llm_web_search: bool = Field(True, validation_alias=AliasChoices("llm_web_search", "claude_web_search"))
    llm_web_search_max_uses: int = Field(2, validation_alias=AliasChoices("llm_web_search_max_uses", "claude_web_search_max_uses"))
    llm_daily_request_limit: int = Field(100, validation_alias=AliasChoices("llm_daily_request_limit", "claude_daily_request_limit"))

    upstox_access_token: str | None = None
    upstox_live_feed: bool | None = None
    live_refresh_seconds: float = 1.0

    terminal_backend_token: str | None = None
    public_site_url: str = "https://tiberius.vercel.app"
    terminal_ws_secret: str | None = None


def parse_frontend_origins(raw: str | None) -> list[str]:
    origins: list[str] = []
    for item in (raw or "").split(","):
        candidate = item.strip()
        if not candidate:
            continue
        try:
            parsed = urlsplit(candidate)
            if (
                parsed.scheme.lower() not in {"http", "https"}
                or not parsed.netloc
                or parsed.username is not None
                or parsed.password is not None
                or parsed.path not in {"", "/"}
                or parsed.query
                or parsed.fragment
            ):
                continue
            origin = f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"
            if origin not in origins:
                origins.append(origin)
        except ValueError:
            continue
    return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()


def get_frontend_origins(settings: Settings) -> list[str]:
    origins = parse_frontend_origins(settings.frontend_origin)
    for production_origin in ("https://tiberius.vercel.app", "https://tiberius-web.vercel.app"):
        if production_origin not in origins:
            origins.append(production_origin)
    if settings.environment.lower() == "production":
        origins = [
            origin for origin in origins
            if origin.startswith("https://")
            and "localhost" not in origin
            and "127.0.0.1" not in origin
        ]
    return origins
