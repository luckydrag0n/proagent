from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_FILES = (
    str(PROJECT_ROOT / ".env"),
    str(PROJECT_ROOT / "backend" / ".env"),
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILES,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM (OpenAI-compatible)
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_temperature: float = 0.2
    llm_timeout_seconds: float = 90.0

    # Academic APIs
    openalex_api_key: str = ""
    openalex_email: str = ""
    semantic_scholar_api_key: str = ""

    # Web Search & Scraping
    tavily_api_key: str = ""
    jina_api_key: str = ""
    firecrawl_api_key: str = ""

    # Runtime & Cache
    cache_db_path: str = "data/advisor_intel.db"
    cache_ttl_hours: int = 168
    max_concurrent_advisors: int = 3
    collector_timeout_seconds: float = 25.0
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    rate_limit_per_hour: int = 20
    max_batch_size: int = 15
    admin_token: str = ""

    @property
    def resolved_db_path(self) -> Path:
        p = Path(self.cache_db_path)
        if not p.is_absolute():
            p = PROJECT_ROOT / p
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_llm_configured(self) -> bool:
        key = (self.llm_api_key or "").strip()
        return bool(key) and key != "your_llm_api_key_here"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
