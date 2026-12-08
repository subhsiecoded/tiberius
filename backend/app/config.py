from functools import lru_cache
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Supabase - only needed once you re-enable login for watchlists/orders.
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_secret: str = ""

    # App-issued short-lived tokens for the live-trading confirmation gate.
    app_secret_key: str = "dev-only-change-me"
    live_intent_ttl_seconds: int = 300

    database_url: str = ""

    # Market data providers.
    finnhub_api_key: str | None = None
    poll_interval_seconds: float = 3.0
    quote_cache_ttl_seconds: int = 5
    candle_cache_ttl_seconds: int = 30

    # Comma-separated exact browser origins are supported, for example:
    # https://tiberius-web.vercel.app,https://tiberius.example.com
    frontend_origin: str = "http://localhost:3000,https://tiberius.vercel.app,https://tiberius-web.vercel.app"
    environment: str = "development"

    # AI advisor (ai-suggest). The model file is HMAC-signed with a key
    # derived from APP_SECRET_KEY; on read-only hosts (serverless) leave the
    # default and the model simply lives in memory for the process lifetime.
    ai_model_path: str = "data/ai_model.json"
    # Pre-trained full-market model shipped with the backend (read-only); the
    # runtime model starts from it. Produced by `python -m app.training.train_market`.
    ai_base_model_path: str = "models/tiberius_market_model.json"
    ai_market_snapshot_path: str = "models/market_snapshot.json"
    # Learn each new trading day across ~100 leading NSE stocks after the close (long-running servers).
    ai_nightly_learning: bool = True
    # Key that signs/verifies model files; defaults to APP_SECRET_KEY. Use the
    # same value where you train and where you deploy.
    ai_model_key: str = ""
    ai_max_universe: int = 40
    ai_history_range: str = "5y"

    # Tiberius AI research mode - any large language model, configured on the
    # server only (never shown to users). Leave unset and the built-in advisor
    # answers everything on its own.
    #   LLM_PROVIDER=anthropic  -> ANTHROPIC_API_KEY (+ optional ANTHROPIC_MODEL)
    #   LLM_PROVIDER=openai     -> any OpenAI-compatible endpoint: LLM_BASE_URL,
    #                              LLM_API_KEY, LLM_MODEL (OpenAI, Gemini, Groq,
    #                              OpenRouter, a local Ollama ...)
    # Older CLAUDE_* variable names are still accepted.
    llm_provider: str = ""
    llm_base_url: str = ""
    llm_api_key: str | None = None
    llm_model: str = ""
    anthropic_api_key: str | None = None
    anthropic_version: str = "2026-10-21"
    anthropic_model: str = Field("claude-haiku-5-5", validation_alias=AliasChoices("anthropic_model", "claude_model"))
    llm_effort: str = Field("medium", validation_alias=AliasChoices("llm_effort", "claude_effort"))
    # OpenAI-compatible reasoning models only (e.g. Groq's openai/gpt-oss-120b): low | medium | high. Empty = omit.
    llm_reasoning_effort: str = ""
    llm_max_tokens: int = Field(8000, validation_alias=AliasChoices("llm_max_tokens", "claude_max_tokens"))
    llm_max_tool_rounds: int = Field(6, validation_alias=AliasChoices("llm_max_tool_rounds", "claude_max_tool_rounds"))
    llm_web_search: bool = Field(True, validation_alias=AliasChoices("llm_web_search", "claude_web_search"))
    llm_web_search_max_uses: int = Field(2, validation_alias=AliasChoices("llm_web_search_max_uses", "claude_web_search_max_uses"))
    llm_daily_request_limit: int = Field(100, validation_alias=AliasChoices("llm_daily_request_limit", "claude_daily_request_limit"))

    # IPO calendar. With an Upstox access token the official Upstox IPO API is
    # used; without one, NSE's public IPO data (best effort).
    upstox_access_token: str | None = None
    # The live feed needs one always-on process. Serverless hosts (Vercel) freeze
    # between requests and start several copies, which also exceeds Upstox's
    # 2-connection limit, so the feed is off there unless forced.
    upstox_live_feed: bool | None = None
    # How often prices refresh while the market is open when there is no streaming feed
    # (Upstox REST quotes / Yahoo). Each refresh is a request to your host, so on a free
    # serverless plan 2-3 seconds stretches the monthly allowance; 1 second is the most live.
    live_refresh_seconds: float = 1.0

    # Server-to-server protection for hosted deployments.
    terminal_backend_token: str | None = None
    terminal_ws_secret: str | None = None


def parse_frontend_origins(raw: str | None) -> list[str]:
    """Return normalized, exact HTTP(S) origins from FRONTEND_ORIGIN.

    Paths, credentials, queries and fragments are intentionally rejected:
    browser Origin headers contain only scheme + authority.
    """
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
    """Return the exact browser origins allowed by this deployment.

    Development may use localhost. Production is restricted to explicitly
    configured HTTPS origins; HTTP and localhost origins are filtered out.
    The default list includes the current Vercel production domain so a fresh
    backend deployment does not silently default to localhost only.
    """
    origins = parse_frontend_origins(settings.frontend_origin)
    # This project's production Vercel domain is an exact trusted origin. Keep
    # it present even when an older backend environment still explicitly sets
    # FRONTEND_ORIGIN to localhost only; deployments can add custom domains.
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
