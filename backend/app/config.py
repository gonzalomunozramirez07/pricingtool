"""Runtime configuration loaded from env. Safe defaults for prototype."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_secret_key: str = "dev-secret-change-me"
    database_url: str = "sqlite:///./pricingtool.db"
    upload_dir: str = "./storage/uploads"
    export_dir: str = "./storage/exports"
    chroma_dir: str = "./storage/chroma"

    anthropic_api_key: str = ""
    anthropic_model_default: str = "claude-sonnet-4-6"
    anthropic_model_heavy: str = "claude-opus-4-7"

    embedding_provider: str = "mock"
    voyage_api_key: str = ""
    openai_api_key: str = ""

    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    for d in (s.upload_dir, s.export_dir, s.chroma_dir):
        Path(d).mkdir(parents=True, exist_ok=True)
    return s
