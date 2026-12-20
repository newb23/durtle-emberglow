"""Runtime configuration, loaded from environment / .env."""
from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DURTLE_", env_file=".env", extra="ignore")

    wanikani_token: str = Field(default="", description="WaniKani v2 personal access token")
    wanikani_base_url: str = "https://api.wanikani.com/v2"
    wanikani_revision: str = "20170710"

    host: str = "0.0.0.0"
    port: int = 8787
    api_key: str = Field(default="", description="Optional shared secret for clients (X-Api-Key)")

    # Polling cadence (seconds). The summary endpoint changes hourly; assignments
    # are cheapest to refresh incrementally with updated_after.
    summary_interval: int = 300
    assignments_interval: int = 600
    subjects_interval: int = 86400
    user_interval: int = 3600

    # Hard floor between outbound API calls (the API allows 60 req/min).
    min_request_interval: float = 1.1

    db_path: str = "/data/emberglow.db"
    log_level: str = "INFO"


def get_settings() -> Settings:
    return Settings()
